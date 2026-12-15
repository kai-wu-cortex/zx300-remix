/* SPDX-License-Identifier: MIT
 * Experimental PANU client; --scan never initiates pairing.
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include "btstack_config.h"
#include "bluetooth_sdp.h"
#include "bluetooth_psm.h"
#include "btstack_memory.h"
#include "btstack_event.h"
#include "btstack_util.h"
#include "hci.h"
#include "gap.h"
#include "l2cap.h"
#include "btstack_run_loop_posix.h"
#include "btstack_tlv_posix.h"
#include "btstack_network.h"
#include "classic/btstack_link_key_db_tlv.h"
#include "classic/bnep.h"
#include "classic/sdp_client.h"
#include "classic/sdp_util.h"
#include "classic/sdp_server.h"
#include "classic/pan.h"

extern const hci_transport_t *zx300_mtk_transport(void);
static btstack_packet_callback_registration_t events;
static btstack_timer_source_t timeout;
static bd_addr_t target;
static int connect_mode, network_up;
static uint16_t bnep_cid, outgoing_size;
static const uint8_t *outgoing;
static uint8_t protocol[256];
static uint16_t nap_psm, protocol_used;
static btstack_tlv_posix_t keys;
static uint8_t panu_record[256];
#ifdef ZX300_PAN_AUDIO
#include "a2dp_source.inc"
#else
static void configure_pan_link(void) {
    /* Keep scheduling best-effort on devices that restrict negative nice values. */
    errno = 0;
    int current = getpriority(PRIO_PROCESS, 0);
    if (!errno && current <= -8)
        printf("PAN_FAST priority=%d\n", current);
    else if (setpriority(PRIO_PROCESS, 0, -8) == 0)
        puts("PAN_FAST priority=-8");
    else
        perror("PAN_FAST setpriority");

    /* Permit role switches while preferring active mode for the data link. */
    gap_set_default_link_policy_settings(LM_LINK_POLICY_ENABLE_ROLE_SWITCH);
}
#endif

/* Track only the phone ACL. The shared client also receives events from
 * the headset, and must not change controller-wide policy for that peer. */
static struct pan_link {
    hci_con_handle_t handle;
    bool sniff, requested;
    unsigned attempts;
    uint32_t last_request;
    uint32_t demand_since, demand_bytes;
} phone = { .handle = HCI_CON_HANDLE_INVALID };

static void pan_link_opened(hci_con_handle_t handle) {
    if (handle != phone.handle) phone = (struct pan_link){ .handle = handle };
    network_up = 1;
}

static void pan_mode_changed(const uint8_t *packet, uint16_t size) {
    if (size < 8 || phone.handle == HCI_CON_HANDLE_INVALID ||
        hci_event_mode_change_get_handle(packet) != phone.handle) return;
    uint8_t status = hci_event_mode_change_get_status(packet);
    uint8_t mode = hci_event_mode_change_get_mode(packet);
    printf("PAN_FAST mode=%u status=%u interval=%u\n", mode, status,
           hci_event_mode_change_get_interval(packet));
    if (status) return;
    phone.sniff = mode == ACL_CONNECTION_MODE_SNIFF;
    if (!phone.sniff) phone.demand_bytes = 0;
    if (mode == ACL_CONNECTION_MODE_ACTIVE) phone.attempts = 0;
}

static void pan_traffic(uint16_t size) {
    if (!phone.sniff || !network_up || !size) return;
    uint32_t now = btstack_run_loop_get_time_ms();
    /* A queued command does not confirm Active. Keep the 2 s and 8 s
     * retries. After three requests, only sustained demand may probe
     * again, at most twice a minute, without a timer waking an idle link. */
    uint32_t delay = phone.attempts < 2 ? 2000u : phone.attempts == 2 ? 8000u : 30000u;
    if (phone.requested && now - phone.last_request < delay) return;
    if (!phone.demand_bytes || now - phone.demand_since >= 1000u) {
        phone.demand_since = now;
        phone.demand_bytes = 0;
    }
    phone.demand_bytes += size;
    /* One large packet or a burst of small TCP packets counts. A gateway
     * ping and its reply (98 bytes each) must not wake the phone. */
    if (phone.attempts >= 3) {
        if (phone.demand_bytes < 2048u) return;
    } else if (size < 128 && phone.demand_bytes < 512u) return;
    phone.demand_bytes = 0;
    phone.requested = true;
    phone.last_request = now;
    if (phone.attempts < 3) ++phone.attempts;
    printf("PAN_FAST exit_sniff=%u\n", gap_sniff_mode_exit(phone.handle));
}

static void handler(uint8_t, uint16_t, uint8_t *, uint16_t);
static void sdp_result(uint8_t, uint16_t, uint8_t *, uint16_t);
static void start_discovery(void) {
    nap_psm = protocol_used = 0;
    int result = sdp_client_query_uuid16(sdp_result, target, BLUETOOTH_SERVICE_CLASS_NAP);
    printf("nap_sdp_start=%d\n", result);
    if (result) exit(5);
}
static void begin_connection(void) {
    /* Bond before querying NAP: a phone may expose its hotspot service only
     * after authorisation. Existing bonds reconnect without another prompt. */
    link_key_t key;
    link_key_type_t key_type;
    bool bonded = gap_get_link_key_for_bd_addr(target, key, &key_type);
    volatile uint8_t *wipe = key;
    for (unsigned i = 0; i < sizeof(key); ++i) wipe[i] = 0;
    if (bonded) { start_discovery(); return; }
    puts("phone_pairing_required=confirm_on_phone");
    int result = gap_dedicated_bonding(target, 0);
    printf("bonding_start=%d\n", result);
    if (result) exit(10);
}
static void finish(btstack_timer_source_t *timer) { (void)timer; puts(connect_mode?"test_finished":"inquiry_timeout"); exit(connect_mode?0:4); }
static void network_cleanup(void) { if (network_up) btstack_network_down(); }
static void outgoing_packet(const uint8_t *packet, uint16_t size) {
    pan_traffic(size);
    outgoing = packet; outgoing_size = size;
    bnep_request_can_send_now_event(bnep_cid);
}
/* SDP query is restricted to NAP. Parse only its L2CAP protocol descriptor. */
static void parse_protocol(uint16_t size) {
    if (!size || de_get_len_safe(protocol, size) != size || de_get_element_type(protocol) != DE_DES) return;
    uint32_t off = de_get_header_size(protocol);
    while (off < size) {
        uint8_t *entry = protocol + off;
        uint32_t len = de_get_len_safe(entry, size - off);
        if (!len) return;
        if (de_get_element_type(entry) == DE_DES) {
            uint32_t at = de_get_header_size(entry);
            uint32_t first = at < len ? de_get_len_safe(entry + at, len - at) : 0;
            if (first && de_get_element_type(entry + at) == DE_UUID &&
                de_get_uuid32(entry + at) == BLUETOOTH_PROTOCOL_L2CAP) {
                at += first;
                if (at < len && de_get_len_safe(entry + at, len - at) == 3)
                    de_element_get_uint16(entry + at, &nap_psm);
            }
        }
        off += len;
    }
}
static void sdp_result(uint8_t type, uint16_t channel, uint8_t *p, uint16_t size) {
    (void)channel;
    if (type != HCI_EVENT_PACKET) return;
    switch (hci_event_packet_get_type(p)) {
    case SDP_EVENT_QUERY_ATTRIBUTE_VALUE: {
        /* Pinned BTstack emits 11-byte BYTE payloads under the VALUE event ID.
         * Its first DES header bytes have length=0 until the length is parsed. */
        if (size != 11 || sdp_event_query_attribute_byte_get_attribute_id(p) != BLUETOOTH_ATTRIBUTE_PROTOCOL_DESCRIPTOR_LIST) break;
        uint16_t len = sdp_event_query_attribute_byte_get_attribute_length(p);
        uint16_t at = sdp_event_query_attribute_byte_get_data_offset(p);
        if (at == 0) protocol_used = 0;
        if (len > sizeof(protocol) || at >= sizeof(protocol) || at != protocol_used) break;
        protocol[protocol_used++] = sdp_event_query_attribute_byte_get_data(p);
        if (len && protocol_used == len) {
            printf("nap_protocol_bytes=%u\n", len);
            parse_protocol(len);
        }
        break;
    }
    case SDP_EVENT_QUERY_COMPLETE: {
        unsigned status = sdp_event_query_complete_get_status(p);
        printf("nap_sdp_status=%u psm=%u\n", status, nap_psm);
        if (status || nap_psm != BLUETOOTH_PSM_BNEP) {
            puts(status ? "pan_error=service_discovery_failed" : "pan_error=hotspot_service_unavailable");
            exit(5);
        }
        int result = bnep_connect(handler, target, nap_psm,
               BLUETOOTH_SERVICE_CLASS_PANU, BLUETOOTH_SERVICE_CLASS_NAP);
        printf("bnep_connect_status=%d\n", result);
        if (result) exit(6);
        break;
    }
    default: break;
    }
}
static void handler(uint8_t type, uint16_t channel, uint8_t *packet, uint16_t size) {
    (void)channel;
    if (type == BNEP_DATA_PACKET) {
        btstack_network_process_packet(packet, size);
        pan_traffic(size);
        return;
    }
    if (type != HCI_EVENT_PACKET || size < 2) return;
    switch (hci_event_packet_get_type(packet)) {
    case BTSTACK_EVENT_STATE:
        printf("hci_state=%u\n", btstack_event_state_get_state(packet));
        if (btstack_event_state_get_state(packet) == HCI_STATE_WORKING) {
            bd_addr_t local; gap_local_bd_addr(local);
            printf("controller_ready=%s\n", bd_addr_to_str(local));
            if (connect_mode) {
                begin_connection();
            } else printf("inquiry_start=%u\n", gap_inquiry_start(8));
        }
        break;
    case GAP_EVENT_INQUIRY_RESULT: {
        bd_addr_t addr; gap_event_inquiry_result_get_bd_addr(packet, addr);
        printf("device=%s", bd_addr_to_str(addr));
        if (gap_event_inquiry_result_get_name_available(packet)) {
            unsigned len = gap_event_inquiry_result_get_name_len(packet);
            printf(" name=%.*s", (int)len, gap_event_inquiry_result_get_name(packet));
        }
        puts("");
        break;
    }
    case GAP_EVENT_INQUIRY_COMPLETE:
        puts("inquiry_complete");
        /* Inquiry is already finished; the 22 s timer is only a watchdog.
         * Do not make every UI search wait out the unused timeout. */
        if(!connect_mode)exit(gap_event_inquiry_complete_get_status(packet)?4:0);
        break;
    case HCI_EVENT_USER_CONFIRMATION_REQUEST: {
        bd_addr_t addr; hci_event_user_confirmation_request_get_bd_addr(packet, addr);
        if (connect_mode && (!memcmp(addr, target, sizeof(addr))
#ifdef ZX300_PAN_AUDIO
                || audio_peer_matches(addr)
#endif
                )) {
            puts("selected_peer_pairing_confirmation=accepted");
            gap_ssp_confirmation_response(addr);
        } else gap_ssp_confirmation_negative(addr);
        break;
    }
    case HCI_EVENT_PIN_CODE_REQUEST: {
        bd_addr_t addr; hci_event_pin_code_request_get_bd_addr(packet, addr);
        gap_pin_code_negative(addr); break;
    }
    case HCI_EVENT_SIMPLE_PAIRING_COMPLETE:
        /* Status only: never log link keys or authentication material. */
        if (size >= 9) printf("pairing_status=%u\n", hci_event_simple_pairing_complete_get_status(packet));
        break;
    case GAP_EVENT_DEDICATED_BONDING_COMPLETED: {
        if (size < 9 || !connect_mode) break;
        bd_addr_t addr;
        gap_event_dedicated_bonding_completed_get_address(packet, addr);
#ifdef ZX300_PAN_AUDIO
        if(audio_peer_matches(addr)){
            audio_bonded(gap_event_dedicated_bonding_completed_get_status(packet));break;
        }
#endif
        if (memcmp(addr, target, sizeof(addr))) break;
        unsigned status = gap_event_dedicated_bonding_completed_get_status(packet);
        printf("bonding_status=%u\n", status);
        if (status) exit(10);
        start_discovery();
        break;
    }
    case HCI_EVENT_AUTHENTICATION_COMPLETE:
        if (size >= 5) printf("authentication_status=%u\n", hci_event_authentication_complete_get_status(packet));
        break;
    case HCI_EVENT_CONNECTION_COMPLETE: {
        if (!connect_mode || size < 13) break;
        bd_addr_t addr;hci_event_connection_complete_get_bd_addr(packet,addr);
        /* Sniff may be negotiated during SDP, before BNEP opens. A new
         * connection (even with a recycled handle) starts in Active. */
        if (!network_up && !hci_event_connection_complete_get_status(packet) &&
            hci_event_connection_complete_get_link_type(packet) == HCI_LINK_TYPE_ACL &&
            !memcmp(addr, target, sizeof(target)))
            phone = (struct pan_link){ .handle = hci_event_connection_complete_get_connection_handle(packet) };
#ifdef ZX300_PAN_AUDIO
        printf("acl_peer=%s handle=%u status=%u\n", !memcmp(addr,target,6)?"phone":audio_peer_matches(addr)?"headphone":"other",
            hci_event_connection_complete_get_connection_handle(packet),hci_event_connection_complete_get_status(packet));
#endif
        break;
    }
    case HCI_EVENT_MODE_CHANGE:
        pan_mode_changed(packet, size);
        break;
    case BNEP_EVENT_CHANNEL_OPENED: {
        /* The connection handle occupies event bytes 17 and 18. */
        if (size < 19) exit(6);
        unsigned status = bnep_event_channel_opened_get_status(packet);
        printf("bnep_open_status=%u\n", status);
        if (status) exit(6);
        bnep_cid = bnep_event_channel_opened_get_bnep_cid(packet);
        printf("PAN_FAST mtu=%u acl_mask=%04x acl_bytes=%u\n",
               bnep_event_channel_opened_get_mtu(packet), hci_usable_acl_packet_types(),
               hci_max_acl_data_packet_length());
        bd_addr_t local; gap_local_bd_addr(local);
        if (btstack_network_up(local)) exit(7);
        pan_link_opened(bnep_event_channel_opened_get_con_handle(packet));
        atexit(network_cleanup);
        printf("pan_interface=%s\n", btstack_network_get_name());
        FILE *f = fopen("/tmp/zx300-pan-r22/interface", "w");
        if (f) { fprintf(f, "%s\n", btstack_network_get_name()); fclose(f); }
#ifdef ZX300_PAN_AUDIO
        /* The global SDP client has finished the phone query by this point. */
        audio_begin();
#endif
        break;
    }
    case BNEP_EVENT_CAN_SEND_NOW:
        if (outgoing_size) {
            int result = bnep_send(bnep_cid, (uint8_t *)outgoing, outgoing_size);
            if (result) { fprintf(stderr,"bnep_send_error=%d\n",result); exit(8); }
            outgoing_size = 0; btstack_network_packet_sent();
        }
        break;
    case BNEP_EVENT_CHANNEL_CLOSED: puts("bnep_closed"); exit(9);
    case HCI_EVENT_HARDWARE_ERROR: puts("controller_hardware_error"); exit(4);
    default: break;
    }
}
int main(int argc, char **argv) {
    unsigned seconds = 180;
    connect_mode = (argc == 3 || argc == 4) && !strcmp(argv[1], "--connect") && sscanf_bd_addr(argv[2], target);
    if (connect_mode && argc == 4) {
        char *end;
        unsigned long value = strtoul(argv[3], &end, 10);
        if (!*argv[3] || *end || (value && (value < 30 || value > 1800))) return 2;
        seconds = (unsigned)value;
    }
    if (!connect_mode && (argc != 2 || strcmp(argv[1], "--scan"))) {
        fprintf(stderr,"usage: %s --scan | --connect BD_ADDR [seconds:0=service,30..1800]\n", argv[0]); return 2;
    }
    umask(077);
    setbuf(stdout, NULL);
    btstack_memory_init();
    btstack_run_loop_init(btstack_run_loop_posix_get_instance());
    hci_init(zx300_mtk_transport(), NULL);
    hci_set_inquiry_mode(INQUIRY_MODE_RSSI_AND_EIR);
    if (connect_mode) {
#ifndef ZX300_PAN_AUDIO
        configure_pan_link();
#endif
        const char *key_path=getenv("ZX300_PAN_KEYS");
        if(!key_path)key_path="/tmp/zx300-pan-r22/keys.tlv";
        const btstack_tlv_t *tlv = btstack_tlv_posix_init_instance(&keys, key_path);
        hci_set_link_key_db(btstack_link_key_db_tlv_get_instance(tlv, &keys));
        gap_set_local_name("ZX300 Remix");
        /* Identify the actual PAN role, including to peers querying our SDP
         * during bonding. Do not impersonate an Apple device or audio profile. */
        gap_set_class_of_device(0x020300); /* Networking, LAN/NAT */
        gap_ssp_set_io_capability(SSP_IO_CAPABILITY_NO_INPUT_NO_OUTPUT);
        gap_ssp_set_auto_accept(0);
    }
    events.callback = handler; hci_add_event_handler(&events);
    l2cap_init();
    if (connect_mode) {
        bnep_init(); bnep_set_required_security_level(LEVEL_2);
        sdp_init();
        uint16_t packet_types[] = { 0x0800, 0x0806, 0 }; /* IPv4 + ARP */
        pan_create_panu_sdp_record(panu_record, sdp_create_service_record_handle(),
            packet_types, NULL, NULL, BNEP_SECURITY_SERVICE_LEVEL_ENFORCED);
        if (de_get_len(panu_record) > sizeof(panu_record) || sdp_register_service(panu_record)) return 3;
#ifdef ZX300_PAN_AUDIO
        if (audio_init()) return 3;
        if (audio.enabled) gap_set_class_of_device(0x220300); /* Networking + audio */
#endif
        btstack_network_init(outgoing_packet);
    }
    if(!connect_mode || seconds) {
        btstack_run_loop_set_timer_handler(&timeout, finish);
        btstack_run_loop_set_timer(&timeout, connect_mode ? seconds * 1000 : 22000);
        btstack_run_loop_add_timer(&timeout);
    }
    hci_power_control(HCI_POWER_ON);
    btstack_run_loop_execute();
    return 0;
}
