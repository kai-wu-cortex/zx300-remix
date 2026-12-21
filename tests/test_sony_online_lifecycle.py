"""Exercise the launcher's actual lifecycle code with deterministic reader I/O.

No Sony libraries, audio, mount, device, network, or Rust compiler are needed.
CC may select a host C compiler (including `zig cc`). This harness embeds the
production function bodies, not a parallel implementation of their transitions.
Reader/indexer events are mocked; real FUSE teardown is covered separately by
test_sony_stream_parent.c and test_sony_stream_drain.c.
"""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools/native-cloud/sony_online_lab.h"


def function(text, name):
    """Extract one whole top-level definition, retaining the production body."""
    start = text.index("static ", text.rfind("\nstatic ", 0, text.index(name + "(")))
    opening = text.index("{", text.index(name + "(", start))
    # Definitions here have balanced braces in comments and string literals.
    depth = 1
    end = opening + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]


PRELUDE = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "sony_diagnostics.h"

enum { SP_WAIT=10, SP_CLEAN, SP_FAILED };
enum { SC_NEXT=4, SC_PREVIOUS, SC_END };
struct sp_parent { bool active,finalized,armed,stop_pending; struct sd_diagnostic diagnostic; };
struct sc_control {
    struct sp_parent pipe;
    struct sd_diagnostic diagnostic;
    struct { unsigned ticket,duration; bool consumed; } slot;
    struct { struct { int producer_pid; } source; } current;
    bool terminal;
};
struct sc_play_clock { uint64_t proven,shared_at; };
struct zx_sony_event { int unused; };
struct zx_sony_transport { int unused; };
static struct {
    bool active,offline,waiting,paused,pcm4_open,clearing,stream_failed;
    bool download_recovering,output_resume,decoder_error,ended;
    int player,index;
    unsigned queue_revision,sony_sequence,received,total,elapsed;
    struct { int pid; } stream;
    char stream_path[512],message[160];
} native;
static struct { bool running; } batch;
static struct { struct { unsigned count; } file; } catalog;
static uint64_t time_ms;
static unsigned polls,drains,downloads,launches,steps;
static int result,progress,step_direction;
static bool idle,local_storage,wireless,balanced,forgetting;
static int jack;
static uint64_t now(void) { return time_ms; }
static const char *native_song(void) { return "123"; }
static const char *nstr(const char *song,const char *key) { (void)key; return song; }
static int nint(const char *song,const char *key) { (void)song;(void)key;return 60000; }
static bool native_wireless_audio(void) { return wireless; }
static bool native_balanced(void) { return balanced; }
static int sony_jack_kind(bool b) { (void)b;return jack; }
static bool online_storage(void) { return local_storage; }
#define ZX_SONY_KEYS_RELEASED idle
static bool decoder_power_pending(void) { return false; }
static bool audio_idle_checked(bool all) { (void)all;return idle; }
static void native_poll_download(void) { ++downloads; }
static int native_stream_progress(const char *p,unsigned *rx,unsigned *total) {
    (void)p;(void)rx;(void)total;return progress;
}
static bool native_forgetting_phone(void) { return forgetting; }
static unsigned zx_sony_transfer_phase(uint64_t start,uint64_t clean,uint64_t at,
                                      bool same,bool released) {
    (void)start;
    return !same||!released ? 0 : clean&&at-clean>=150 ? 2 : 1;
}
static void native_step(int direction) { ++steps;step_direction=direction; }
static void sc_drain(struct sc_control *c,uint64_t at) { (void)c;(void)at;++drains; }
static bool online_final_match(void) { return true; }
static bool online_launch(uint64_t at) { (void)at;++launches;return false; }
static bool sc_clock_start_expired(struct sc_play_clock *c,uint64_t at,uint64_t t) {
    (void)c;(void)at;(void)t;return false;
}
static bool sc_clock_observe(struct sc_play_clock *c,void *slot,uint64_t t,void *out) {
    (void)c;(void)slot;(void)t;(void)out;return false;
}
static int sc_poll(struct sc_control *c,const char *indexer,uint64_t at,
                   const struct zx_sony_transport *clock,struct zx_sony_event *event) {
    (void)indexer;(void)at;(void)clock;(void)event;++polls;
    if(result!=SP_WAIT) { c->pipe.active=false;c->terminal=true; }
    return result;
}
static void sc_clock_event(struct sc_play_clock *c,void *slot,uint64_t t,int r,void *e) {
    (void)c;(void)slot;(void)t;(void)r;(void)e;
}
static void native_wake(bool active) { (void)active; }
static bool native_should_wake(void) { return false; }
#define SC_INDEXER "/test-only-indexer"
'''

CASES = r'''
static void setup(void) {
    memset(&online,0,sizeof(online));memset(&native,0,sizeof(native));
    memset(&online_diagnostic,0,sizeof(online_diagnostic));
    memset(&catalog,0,sizeof(catalog));memset(&batch,0,sizeof(batch));
    polls=drains=downloads=launches=steps=0;step_direction=99;
    time_ms=2000;result=SP_WAIT;progress=0;
    idle=local_storage=true;wireless=balanced=forgetting=false;jack=1;
    native.active=native.waiting=true;native.stream.pid=42;
    native.sony_sequence=online.control.slot.ticket=8;
    native.queue_revision=online.revision=7;
    native.received=32768;native.total=1048576;
    strcpy(native.stream_path,"producer");strcpy(online.path,"producer");
    strcpy(online.id,"123");online.began=1000;online.jack=1;
    online.control.pipe.active=true;
    online.control.current.source.producer_pid=42;
    online_diagnostic.began=online.began;
    online.control.pipe.diagnostic.frames=7;online.control.diagnostic.frames=3;
}
static void tick(void) {
    /* Same lifecycle gate as native_playback_tick. */
    if(online_busy())online_tick();
}
static void drain_keeps_reservation(void) {
    setup();assert(online_busy()&&online_current());
    assert(online_cancel());assert(online.stopping&&online_busy());
    assert(!online_current()&&drains==1);
    assert(online_cancel()); /* repeated close must not fall through */
    unsigned initial=drains;
    for(int i=0;i<20;i++) { time_ms+=50;tick(); }
    assert(polls==20&&downloads==20&&drains>=initial);
    assert(online_busy()&&online.control.pipe.active&&native.stream.pid==42);
    assert(!launches&&!steps);
    result=SP_CLEAN;time_ms+=50;tick();
    assert(!online_busy()&&!online.began&&!online.stopping);
    assert(!online_cancel()&&native.stream.pid==42&&!native.waiting);
    assert(online_diagnostic.terminal&&online_diagnostic.result==SP_CLEAN);
    assert(online_diagnostic.reader.frames==7&&online_diagnostic.indexer.frames==3);
    assert(online_diagnostic.reason==SD_ONLINE_CANCEL&&!online_diagnostic.quarantined);
    assert(strstr(native.message,"Sony")!=NULL);
}
static void indexer_reap_is_part_of_clean(void) {
    setup();online_cancel();
    /* Reader exited, but controller must await the indexer's exit. */
    online.control.pipe.active=false;online.control.terminal=true;
    tick();assert(online_busy()&&polls==1);
    result=SP_CLEAN;tick();assert(!online_busy()&&polls==2);
}
static void quarantine_keeps_reservation(void) {
    setup();online_cancel();result=SP_FAILED;tick();
    assert(online.quarantine&&online_busy()&&native.decoder_error);
    assert(online_diagnostic.terminal&&online_diagnostic.result==SP_FAILED&&online_diagnostic.quarantined);
    unsigned before=polls;
    assert(online_cancel());tick();
    assert(online_busy()&&online.quarantine&&polls==before&&!launches&&!steps);
}
static void cancelled_before_launch(void) {
    setup();online.control.pipe.active=false;
    assert(online_cancel()&&online_busy());tick();
    assert(!online_busy()&&!launches&&!polls&&native.stream.pid==42);
}
static void next_waits_for_clean_and_idle(void) {
    setup();online.stopping=true;online.step=SC_NEXT;online.step_at=2000;
    assert(online_selection());
    tick();assert(online_busy()&&!steps&&polls==1);
    time_ms=2050;result=SP_CLEAN;tick();
    assert(online_busy()&&online.clean_at==2050&&!steps);
    time_ms=2199;tick();assert(online_busy()&&!steps);
    time_ms=2200;tick();assert(!online_busy()&&steps==1&&step_direction==1);
}
static void route_loss_does_not_skip_drain(void) {
    setup();online.stopping=true;online.step=SC_NEXT;online.step_at=time_ms;
    jack=0;tick();
    assert(online_busy()&&!online.step&&!steps&&polls==1);
    result=SP_CLEAN;tick();assert(!online_busy()&&!steps);
}
int main(void) {
    drain_keeps_reservation();indexer_reap_is_part_of_clean();
    quarantine_keeps_reservation();cancelled_before_launch();
    next_waits_for_clean_and_idle();route_loss_does_not_skip_drain();
    puts("SONY_ONLINE_LIFECYCLE_OK 6 cases");return 0;
}
'''


class OnlineLifecycle(unittest.TestCase):
    def test_reader_ownership_and_terminal_transitions(self):
        compiler = shlex.split(os.environ["CC"]) if os.environ.get("CC") else None
        if not compiler:
            for name in ("cc", "clang", "gcc"):
                if shutil.which(name):
                    compiler = [shutil.which(name)]
                    break
        if not compiler and shutil.which("zig"):
            compiler = [shutil.which("zig"), "cc"]
        if not compiler:
            self.skipTest("Set CC to a host C compiler (for example, zig cc)")
        text = SOURCE.read_text(encoding="utf-8")
        state = text[text.index("static struct {"):text.index("} online;") + len("} online;")]
        diagnostic = (SOURCE.parent / "sony_online_diagnostics.h").read_text(encoding="utf-8")
        diagnostic = diagnostic[diagnostic.index("struct so_diagnostic {"):diagnostic.index("\n};") + 3]
        code = PRELUDE + diagnostic + "\nstatic struct so_diagnostic online_diagnostic;\n" + state + "\n" + "\n".join(
            function(text, name) for name in (
                "online_diagnostic_capture", "online_busy", "online_selection", "online_current", "online_released",
                "online_cancel", "online_end", "online_tick")) + CASES
        with tempfile.TemporaryDirectory(prefix="sony-lifecycle-") as folder:
            src = Path(folder) / "lifecycle.c"
            exe = Path(folder) / ("lifecycle.exe" if os.name == "nt" else "lifecycle")
            src.write_text(code, encoding="utf-8")
            built = subprocess.run(compiler + ["-std=c11", "-O0", "-UNDEBUG", "-I" + str(SOURCE.parent), str(src), "-o", str(exe)],
                                   capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            self.assertIn("SONY_ONLINE_LIFECYCLE_OK 6 cases", ran.stdout)


if __name__ == "__main__":
    unittest.main()
