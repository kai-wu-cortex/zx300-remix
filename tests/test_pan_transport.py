"""Exercise the real MTK H4 receive loop without a controller or pairing data."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


PAN = Path(__file__).resolve().parents[1] / "tools" / "pan"


class PanTransport(unittest.TestCase):
    def compile_and_run(self, harness, *, bt=None):
        cc = os.environ.get("ZX300_TEST_CC", "cc")
        if "ZX300_TEST_CC" not in os.environ and not shutil.which(cc):
            self.skipTest("C compiler required")
        args = [cc] + (["cc"] if Path(cc).stem.lower() == "zig" else [])
        args += ["-std=c11", "-Wall", "-Wextra", "-Werror", "-UNDEBUG", "-I" + str(PAN)]
        if bt:
            args += ["-I" + str(bt / "src"), str(bt / "src/btstack_util.c"),
                     str(bt / "src/hci_dump.c")]
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "transport.c"
            src.write_text(harness, encoding="utf-8")
            for audio in (False, True):
                with self.subTest(audio=audio):
                    exe = src.with_name("combo" if audio else "pan")
                    if os.name == "nt":
                        exe = exe.with_suffix(".exe")
                    flags = ["-DZX300_PAN_AUDIO"] if audio else []
                    subprocess.run(args + flags + [str(src), "-o", str(exe)], check=True)
                    subprocess.run([str(exe)], check=True, timeout=10)

    def test_phone_mode_and_traffic(self):
        bt = Path(os.environ.get("ZX300_BTSTACK", PAN.parents[1] / "build/pan-r22/btstack"))
        if not (bt / "src/btstack_event.h").exists():
            self.skipTest("pinned BTstack source required")
        source = (PAN / "pan_client.c").read_text(encoding="utf-8")
        policy = source[source.index("static struct pan_link {"):source.index("static void handler(")]
        cases = source[source.index("    case HCI_EVENT_CONNECTION_COMPLETE:"):
                       source.index("    case BNEP_EVENT_CHANNEL_OPENED:")]
        self.compile_and_run(r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "btstack_event.h"
#include "hci.h"
#include "gap.h"
static int network_up, connect_mode = 1;
static bd_addr_t target = {1,2,3,4,5,6};
static uint32_t now;
static unsigned requests;
uint32_t btstack_run_loop_get_time_ms(void) { return now; }
uint8_t gap_sniff_mode_exit(hci_con_handle_t handle) {
    assert(handle == 42);
    return ++requests == 1 ? 1 : 0;
}
#ifdef ZX300_PAN_AUDIO
static bool audio_peer_matches(const uint8_t *addr) { return addr[0] == 7; }
#endif
""" + policy + r"""
static void event(uint8_t *packet, uint16_t size) {
    switch (packet[0]) {
""" + cases + r"""
    default: break;
    }
}
int main(void) {
    uint8_t acl[] = {HCI_EVENT_CONNECTION_COMPLETE,11,0,42,0,6,5,4,3,2,1,1,0};
    uint8_t mode[] = {HCI_EVENT_MODE_CHANGE,6,0,42,0,ACL_CONNECTION_MODE_SNIFF,12,0};
    event(acl,12);
    assert(phone.handle == HCI_CON_HANDLE_INVALID);
    event(acl,13);
    event(mode,7);
    assert(!phone.sniff);
    event(mode,8); /* early Sniff during SDP */
    acl[3] = 43; acl[10] = 7; event(acl,13); /* headset */
    pan_traffic(1500);
    assert(!requests && phone.sniff && phone.handle == 42);
    pan_link_opened(42);
    pan_traffic(98); /* gateway heartbeat */
    assert(!requests);
    now = UINT32_MAX - 100;
    pan_traffic(1500); /* synchronous rejection */
    mode[3] = 43; mode[5] = ACL_CONNECTION_MODE_ACTIVE; event(mode,8);
    mode[3] = 42; mode[2] = 1; event(mode,8); /* failed Active */
    now += 1999; pan_traffic(1500); assert(requests == 1);
    ++now; pan_traffic(1500); assert(requests == 2);
    mode[2] = 0; mode[5] = ACL_CONNECTION_MODE_SNIFF; event(mode,8);
    now += 7999; pan_traffic(1500); assert(requests == 2);
    ++now; pan_traffic(1500); assert(requests == 3);
    now += 30000; event(mode,8); pan_traffic(1500); assert(requests == 3);
    mode[5] = ACL_CONNECTION_MODE_ACTIVE; event(mode,8);
    pan_traffic(1500); assert(requests == 3);
    mode[5] = ACL_CONNECTION_MODE_SNIFF; event(mode,8);
    assert(requests == 3); /* idle */
    pan_traffic(1500); assert(requests == 4);
    mode[5] = ACL_CONNECTION_MODE_ACTIVE; event(mode,8);
    mode[5] = ACL_CONNECTION_MODE_SNIFF; event(mode,8);
    pan_traffic(1500); assert(requests == 4); /* no rapid wake loop */
    pan_link_opened(44);
    event(mode,8); /* stale event for the old phone handle */
    now += 30000; pan_traffic(1500);
    assert(!phone.sniff && !phone.requested && !phone.attempts && requests == 4);
    /* A new phone session. Sparse heartbeat pairs must never wake it.
     * A burst of small TCP control frames can carry a real request. */
    pan_link_opened(42);
    event(mode,8);
    for (unsigned i=0; i<5; ++i) {
        pan_traffic(98); pan_traffic(98);
        now += 30000;
    }
    assert(requests == 4);
    for (unsigned i=0; i<8; ++i) { pan_traffic(66); now += 30; }
    assert(requests == 5);
    now += 2000; pan_traffic(1500);
    now += 8000; pan_traffic(1500);
    assert(requests == 7);
    /* After the initial three attempts a transfer that is still in Sniff
     * gets one probe per 30 s at most. Idle and trickle traffic do not. */
    now += 29999; pan_traffic(1500); pan_traffic(1500);
    assert(requests == 7);
    now++; pan_traffic(1500);
    now += 1000; pan_traffic(1500);
    assert(requests == 7);
    now += 5; pan_traffic(1500);
    assert(requests == 8);
    now += 2001; pan_traffic(1500); pan_traffic(1500);
    assert(requests == 8);
    mode[5] = ACL_CONNECTION_MODE_ACTIVE; event(mode,8);
    now += 30000; pan_traffic(1500); pan_traffic(1500);
    assert(requests == 8 && phone.attempts == 0);
    return 0;
}
""", bt=bt)

    def test_coalesced_and_fragmented_h4(self):
        source = (PAN / "mtk_transport.c").read_text(encoding="utf-8")
        reader = source[source.index("static int read_h4_chunk("):source.index("static int open_radio(")]
        harness = r"""
#include <errno.h>
#include <setjmp.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "btstack_config.h"
#define assert(c) do { if (!(c)) { fprintf(stderr, "Failed: %s\n", #c); exit(1); } } while (0)

typedef int btstack_data_source_t;
typedef int btstack_data_source_callback_type_t;
enum { HCI_ACL_DATA_PACKET = 2, HCI_SCO_DATA_PACKET = 3, HCI_EVENT_PACKET = 4 };
static int radio_fd;
static uint8_t rx[HCI_INCOMING_PRE_BUFFER_SIZE + 4096];
static size_t used, available, consumed, packets, moved, copies;
static uint8_t wire[16384];
static size_t delivered;
static size_t read_limit, reads;
static jmp_buf failed;
static const char *failure;

static ptrdiff_t fake_read(int fd, void *dst, size_t cap) {
    (void)fd;
    ++reads;
    size_t n = available - consumed;
    if (!n) { errno = EAGAIN; return -1; }
    if (read_limit && n > read_limit) n = read_limit;
    if (n > cap) n = cap;
    memcpy(dst, wire + consumed, n);
    consumed += n;
    return (ptrdiff_t)n;
}
static void transport_failure(const char *why) {
    failure = why;
    longjmp(failed, 1);
}
static void receive_packet(uint8_t type, uint8_t *packet, uint16_t len) {
    assert(delivered + 1u + len <= consumed);
    assert(type == wire[delivered]);
    assert(!memcmp(packet, wire + delivered + 1, len));
    delivered += 1u + len;
    ++packets;
    /* BNEP reconstructs Ethernet headers in the space preceding a frame. */
    assert(packet >= rx + HCI_INCOMING_PRE_BUFFER_SIZE);
    memset(packet - HCI_INCOMING_PRE_BUFFER_SIZE, 0xab, HCI_INCOMING_PRE_BUFFER_SIZE);
}
static void *track_move(void *dst, const void *src, size_t n) {
    if (n) { ++copies; moved += n; }
    return memmove(dst, src, n);
}
#define read fake_read
#define ssize_t ptrdiff_t
#define memmove track_move
""" + reader + r"""
static void feed(size_t end) {
    available = end;
    read_ready(NULL, 0);
    assert(used == consumed - delivered);
    assert(!memcmp(rx + HCI_INCOMING_PRE_BUFFER_SIZE, wire + delivered, used));
}
static void reject(const char *why, size_t len) {
    used = consumed = delivered = 0;
    if (!setjmp(failed)) { feed(len); assert(0); }
    assert(!strcmp(failure, why));
}
int main(void) {
    for (unsigned i = 0; i < 128; ++i) {
        const uint8_t event[] = {4, 0x13, 5, 1, 0, 0, (uint8_t)i, 0};
        memcpy(wire + i * sizeof(event), event, sizeof(event));
    }
    feed(1024);
    assert(packets == 128 && used == 0 && moved == 0 && reads == 1);
    const uint8_t mixed[] = {3, 0, 0, 1, 8, 4, 0x10, 1, 0, 2, 0, 0, 0xdc, 5};
    memcpy(wire + 1024, mixed, sizeof(mixed));
    for (unsigned i = 0; i < 1500; ++i) wire[1038 + i] = (uint8_t)i;
    feed(1035); /* SCO, event and two bytes of the ACL header */
    assert(packets == 130 && used == 2 && copies == 1 && moved == 2);
    feed(1035); /* EAGAIN must preserve that header */
    for (size_t i = 1036; i <= 2538; ++i) feed(i);
    assert(packets == 131 && used == 0 && copies == 1);
    const uint8_t full[] = {2, 0, 0, 0xfb, 0x0f};
    memcpy(wire + 2538, full, sizeof(full));
    feed(6634);
    assert(packets == 132 && used == 0);
    /* A full 4 KiB radio read spans two ACL frames and part of a third. */
    consumed = delivered = packets = moved = copies = 0;
    for (unsigned i = 0; i < 3; ++i) {
        const uint8_t acl[] = {2, 0, 0x20, 0xdc, 5};
        memcpy(wire + i * 1505, acl, sizeof(acl));
        memset(wire + i * 1505 + 5, i + 1, 1500);
    }
    feed(4096);
    assert(packets == 2 && used == 1086 && moved == 1086 && copies == 1);
    feed(4515);
    assert(packets == 3 && used == 0 && copies == 1);
    /* Under backlog a single readiness dispatch should drain two reads,
     * then yield to TAP ACKs and audio timers even if more data is ready. */
    consumed = delivered = packets = moved = copies = 0;
    for (unsigned i = 0; i < 9; ++i) {
        const uint8_t acl[] = {2, 0, 0x20, 0xdc, 5};
        memcpy(wire + i * 1505, acl, sizeof(acl));
        memset(wire + i * 1505 + 5, i + 1, 1500);
    }
    feed(9 * 1505);
    assert(packets == 4 && consumed == 2 * 1505 + 4096 && used == 1086);
    feed(9 * 1505);
    assert(packets == 8 && used == 1086);
    feed(9 * 1505);
    assert(packets == 9 && used == 0 && copies == 4);
    /* 1500 IP bytes with a 3-byte compressed BNEP header and a 4-byte
     * L2CAP header. Simulate a 1021-byte ACL boundary on the MTK driver.
     * Preserve both original H4 packets; BTstack owns reassembly. */
    consumed = delivered = packets = moved = copies = reads = 0;
    const uint8_t start[] = {2, 42, 0x20, 0xfd, 3, 0xdf, 5, 0x40, 0, 2, 8, 0};
    const uint8_t tail[]  = {2, 42, 0x10, 0xe6, 1};
    memcpy(wire, start, sizeof(start));
    memcpy(wire + 1026, tail, sizeof(tail));
    read_limit = 1026;
    feed(1517);
    assert(packets == 2 && reads == 2 && used == 0 && copies == 0);
    consumed = delivered = packets = reads = 0;
    feed(1026); /* delayed continuation: no spinning on EAGAIN */
    assert(packets == 1 && reads == 2 && used == 0);
    feed(1517);
    assert(packets == 2 && reads == 3 && used == 0);
    read_limit = 0;
    wire[0] = 0xff;
    reject("H4_type", 1);
    memcpy(wire, full, sizeof(full));
    ++wire[3];
    reject("H4_length", 5);
    return 0;
}
"""
        self.compile_and_run(harness)
