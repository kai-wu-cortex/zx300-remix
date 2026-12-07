"""Validate PAN wire records and the real NAP parser with pinned BTstack.

Run with ZX300_BTSTACK=/path/to/btstack (the same commit as the ARM build).
No Bluetooth hardware or account state is accessed.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BT = Path(os.environ.get("ZX300_BTSTACK", ROOT / "build/pan-r22/btstack"))


@unittest.skipUnless((BT / "src/classic/pan.c").exists(), "pinned BTstack source required")
class PanSDP(unittest.TestCase):
    def test_bond_before_discovery_and_reuse_saved_key(self):
        source = (ROOT / "tools/pan/pan_client.c").read_text()
        flow = source[source.index("static void start_discovery("):source.index("static void finish(")]
        case = source[source.index("    case GAP_EVENT_DEDICATED_BONDING_COMPLETED:"):source.index("    case HCI_EVENT_AUTHENTICATION_COMPLETE:")]
        harness = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>
#include "gap.h"
#include "bluetooth_sdp.h"
#include "btstack_event.h"
#include "classic/sdp_client.h"
static bd_addr_t target = {1,2,3,4,5,6};
static int connect_mode=1, saved, bonds, queries, stopped;
static uint16_t nap_psm, protocol_used;
static jmp_buf failed;
static void stop_test(int code) { stopped=code; longjmp(failed,1); }
#define exit stop_test
static void sdp_result(uint8_t t,uint16_t c,uint8_t*p,uint16_t n) {(void)t;(void)c;(void)p;(void)n;}
bool gap_get_link_key_for_bd_addr(bd_addr_t a,link_key_t k,link_key_type_t*t) {
    assert(!memcmp(a,target,6)); memset(k,0xaa,sizeof(link_key_t)); *t=0; return saved;
}
int gap_dedicated_bonding(bd_addr_t a,int mitm) {assert(!memcmp(a,target,6));assert(!mitm);++bonds;return 0;}
uint8_t sdp_client_query_uuid16(btstack_packet_handler_t cb,bd_addr_t a,uint16_t uuid) {
    assert(cb==sdp_result && !memcmp(a,target,6) && uuid==BLUETOOTH_SERVICE_CLASS_NAP);++queries;return 0;
}
''' + flow + '\nstatic void event(uint8_t *packet, uint16_t size) {switch(packet[0]) {\n' + case + r'''
default:break;}}
int main(void) {
    begin_connection(); assert(bonds==1 && queries==0);
    uint8_t ok[]={GAP_EVENT_DEDICATED_BONDING_COMPLETED,7,0,6,5,4,3,2,1};
    event(ok,8); assert(queries==0);
    ok[3]=7;event(ok,9);assert(queries==0);ok[3]=6;
    event(ok,9);assert(queries==1);
    saved=1;begin_connection();assert(queries==2 && bonds==1);
    ok[2]=5;
    if (!setjmp(failed)) {event(ok,9);assert(0);}
    assert(stopped==10 && queries==2);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'test.c').write_text(harness)
            subprocess.run(['cc','-std=c11','-fsanitize=address,undefined',
                '-I'+str(ROOT/'tools/pan'),'-I'+str(BT/'src'),str(p/'test.c'),
                str(BT/'src/btstack_util.c'),str(BT/'src/hci_dump.c'),'-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)

    def test_panu_record_and_nap_parser(self):
        self.assertEqual(subprocess.check_output(
            ["git", "-C", str(BT), "rev-parse", "HEAD"], text=True).strip(),
            "80847419689c627717684551d3dde0e8c47299cf")
        source = (ROOT / "tools/pan/pan_client.c").read_text()
        parser = source[source.index("static void parse_protocol("):source.index("static void sdp_result(", source.index("static void parse_protocol("))]
        record = source[source.index("uint16_t packet_types[]"):source.index("if (de_get_len(panu_record)")]
        record = record.replace("sdp_create_service_record_handle()", "0x10002")
        harness = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "bluetooth.h"
#include "bluetooth_sdp.h"
#include "bluetooth_psm.h"
#include "classic/sdp_util.h"
#include "classic/pan.h"
static uint8_t protocol[256], panu_record[256];
static uint16_t nap_psm;
''' + parser + '\nint main(void) {\n' + record + r'''
    unsigned len = de_get_len(panu_record);
    assert(len <= sizeof(panu_record));
    assert(de_get_len_safe(panu_record, len) == len);
    uint8_t *classes = sdp_get_attribute_value_for_attribute_id(panu_record, BLUETOOTH_ATTRIBUTE_SERVICE_CLASS_ID_LIST);
    assert(classes && de_get_uuid32(classes + de_get_header_size(classes)) == BLUETOOTH_SERVICE_CLASS_PANU);
    uint8_t *security = sdp_get_attribute_value_for_attribute_id(panu_record, BLUETOOTH_ATTRIBUTE_SECURITY_DESCRIPTION);
    uint16_t value;
    assert(security && de_element_get_uint16(security, &value));
    assert(value == BNEP_SECURITY_SERVICE_LEVEL_ENFORCED);
    /* Construct a real peer NAP response; exercise byte reassembly/parser. */
    uint8_t nap[512] = {0};
    pan_create_nap_sdp_record(nap, 0x10003, packet_types, NULL, NULL,
        BNEP_SECURITY_SERVICE_LEVEL_ENFORCED, PAN_NET_ACCESS_TYPE_OTHER, 1000000, NULL, NULL);
    uint8_t *descriptor = sdp_get_attribute_value_for_attribute_id(nap, BLUETOOTH_ATTRIBUTE_PROTOCOL_DESCRIPTOR_LIST);
    assert(descriptor);
    unsigned n = de_get_len(descriptor);
    assert(n < sizeof(protocol));
    memcpy(protocol, descriptor, n);
    parse_protocol(n);
    assert(nap_psm == BLUETOOTH_PSM_BNEP);
    /* Truncated records must not produce a usable endpoint. */
    for (unsigned i=0; i<n; ++i) {
        nap_psm = 0; parse_protocol(i); assert(!nap_psm);
    }
    memset(protocol, 0, sizeof(protocol));
    parse_protocol(sizeof(protocol)); assert(!nap_psm);
    puts("PANU advertisement and NAP descriptor validated");
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "test.c").write_text(harness)
            subprocess.run(["cc", "-std=c11", "-D_GNU_SOURCE", "-fsanitize=address,undefined",
                "-I" + str(ROOT / "tools/pan"), "-I" + str(BT / "src"),
                str(p / "test.c"), str(BT / "src/classic/pan.c"),
                str(BT / "src/classic/sdp_util.c"), str(BT / "src/btstack_util.c"),
                str(BT / "src/hci_dump.c"), "-o", str(p / "test")], check=True)
            subprocess.run([str(p / "test")], check=True)


if __name__ == "__main__":
    unittest.main()
