/* SPDX-License-Identifier: MIT
 * ZX300 libbtdrv H4 transport. Only run after exclusive radio handoff.
 * No persistent driver, firmware, NVRAM or link-key modifications here.
 */
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "btstack_config.h"
#include "bluetooth.h"
#include "btstack_run_loop.h"
#include "hci_transport.h"

static int radio_fd = -1;
static void (*disable_radio)(int);
static btstack_data_source_t radio_source;
static void (*receive_packet)(uint8_t, uint8_t *, uint16_t);
static uint8_t rx[HCI_INCOMING_PRE_BUFFER_SIZE + 4096];
static size_t used;

static void close_at_exit(void) {
    if (radio_fd >= 0) { disable_radio(radio_fd); radio_fd = -1; }
}
static void transport_failure(const char *why) {
    fprintf(stderr, "transport_failure=%s errno=%d\n", why, errno);
    exit(3);
}
static int read_h4_chunk(int extra) {
    uint8_t *const start = rx + HCI_INCOMING_PRE_BUFFER_SIZE;
    uint8_t *b = start;
    size_t room = 4096 - used;
    ssize_t n = read(radio_fd, start + used, room);
    if (n < 0 && (errno == EAGAIN || errno == EINTR)) return 0;
    if (extra && n == 0) return 0;
    if (n <= 0) transport_failure("read");
    int backlog = (size_t)n == room;
    used += (size_t)n;
    while (used) {
        size_t header, len;
        switch (b[0]) {
        case HCI_EVENT_PACKET: header = 3; break;
        case HCI_ACL_DATA_PACKET: header = 5; break;
        case HCI_SCO_DATA_PACKET: header = 4; break;
        default: transport_failure("H4_type"); return 0;
        }
        if (used < header) break;
        len = header + (b[0] == HCI_ACL_DATA_PACKET ? (size_t)(b[3] | b[4] << 8) : b[header - 1]);
        if (len > 4096) transport_failure("H4_length");
        if (used < len) break;
        /* A full-size IP packet can span ACL packets even on a short
         * driver read. Peek at the last first-fragment's L2CAP length
         * before BTstack consumes the buffer. Never reassemble it here. */
        if (!extra && used == len && b[0] == HCI_ACL_DATA_PACKET &&
            len >= 9 && (b[2] & 0x30) == 0x20) {
            size_t l2cap_len = b[5] | b[6] << 8;
            if (l2cap_len > len - 9 && l2cap_len <= HCI_ACL_PAYLOAD_SIZE - 4) backlog = 1;
        }
#ifdef ZX300_PAN_AUDIO
        if (b[0] == HCI_ACL_DATA_PACKET && len >= 13 && (b[2] & 0x30) != 0x10 &&
            b[7] == 1 && b[8] == 0) {
            unsigned at=9;
            while(at+4<=len){
                unsigned count=b[at+2]|b[at+3]<<8;
                if(at+4+count>len)break;
                if(b[at]==6&&count==4)printf("l2cap_remote_disconnect handle=%u dcid=%u scid=%u\n",
                    (b[1]|b[2]<<8)&0xfff,b[at+4]|b[at+5]<<8,b[at+6]|b[at+7]<<8);
                at+=4+count;
            }
        }
        /* Status/handle only; never log addresses, pairing material or PCM. */
        if (b[0] == HCI_EVENT_PACKET && b[1] == 0x05 && len == 7)
            printf("hci_disconnect_status=%u handle=%u reason=%u\n", b[3], b[4] | b[5] << 8, b[6]);
        if (b[0] == HCI_EVENT_PACKET && b[1] == 0x03 && len == 14)
            printf("hci_connection_status=%u handle=%u type=%u\n", b[3], b[4] | b[5] << 8, b[12]);
#endif
        receive_packet(b[0], b + 1, (uint16_t)(len - 1));
        b += len;
        used -= len;
    }
    /* BTstack consumes each frame synchronously. Its Ethernet pre-buffer
     * may overlap consumed frames. Only retain the final partial H4 frame. */
    if (used && b != start) memmove(start, b, used);
    return backlog;
}
static void read_ready(btstack_data_source_t *ds, btstack_data_source_callback_type_t type) {
    (void)ds; (void)type;
    /* A full read can leave a split ACL frame and more radio data queued.
     * The descriptor is O_NONBLOCK. Drain one more chunk at most before
     * yielding to the TAP (TCP ACKs) and the headset's 5 ms audio tick. */
    if (read_h4_chunk(0) && radio_fd >= 0) (void)read_h4_chunk(1);
}
static int open_radio(void) {
    void *lib = dlopen("/system/lib/libbtdrv.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return -1; }
    int (*enable_radio)(void) = dlsym(lib, "mtk_bt_enable");
    disable_radio = dlsym(lib, "mtk_bt_disable");
    if (!enable_radio || !disable_radio) return -1;
    radio_fd = enable_radio();
    printf("mtk_enable_fd=%d\n", radio_fd);
    if (radio_fd < 0) return -1;
    atexit(close_at_exit);
    int flags = fcntl(radio_fd, F_GETFL);
    if (flags < 0 || fcntl(radio_fd, F_SETFL, flags | O_NONBLOCK) < 0) transport_failure("nonblock");
    btstack_run_loop_set_data_source_fd(&radio_source, radio_fd);
    btstack_run_loop_set_data_source_handler(&radio_source, read_ready);
    btstack_run_loop_enable_data_source_callbacks(&radio_source, DATA_SOURCE_CALLBACK_READ);
    btstack_run_loop_add_data_source(&radio_source);
    return 0;
}
static int close_radio(void) {
    btstack_run_loop_remove_data_source(&radio_source);
    close_at_exit(); return 0;
}
static void register_handler(void (*handler)(uint8_t, uint8_t *, uint16_t)) { receive_packet = handler; }
static int send_packet(uint8_t type, uint8_t *packet, int size) {
    uint8_t buf[4096];
    if (size < 0 || (size_t)size + 1 > sizeof(buf)) transport_failure("send_length");
    buf[0] = type; memcpy(buf + 1, packet, (size_t)size);
    size_t sent = 0, total = (size_t)size + 1;
    unsigned attempts = 0;
    while (sent < total) {
        ssize_t n = write(radio_fd, buf + sent, total - sent);
        if (n > 0) { sent += (size_t)n; continue; }
        if (n < 0 && (errno == EAGAIN || errno == EINTR || errno == ENOSPC) && ++attempts <= 10) {
            struct pollfd p = {radio_fd, POLLOUT, 0};
            poll(&p, 1, 20); continue;
        }
        transport_failure("write");
    }
    return 0;
}
const hci_transport_t *zx300_mtk_transport(void) {
    static const hci_transport_t t = {
        .name = "ZX300 libbtdrv H4", .open = open_radio, .close = close_radio,
        .register_packet_handler = register_handler, .send_packet = send_packet
    };
    return &t;
}
