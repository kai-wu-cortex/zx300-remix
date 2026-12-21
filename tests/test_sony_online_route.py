"""Run the actual decoder routing and online admission bodies with fake I/O.

This exercises the stock + online-lab macro combination, plus the ordinary
stock and library-only builds. No audio, Sony library, device or network opens.
"""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "tools/native-cloud"


def function(text, name):
    start = text.rfind("\nstatic ", 0, text.index(name + "(")) + 1
    opening = text.index("{", text.index(name + "(", start))
    end, depth = opening + 1, 1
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
#include "playback_session.h"
#define NCACHE "/fake/cache"
#define NETEASE_MUSIC_ROOT "/fake/music"
#define SC_READER "/fake/reader"
#define SC_INDEXER "/fake/indexer"
#define X_OK 1
struct stat { unsigned st_mode; unsigned st_size; };
#define S_ISREG(mode) ((mode)==1)
static struct {
    bool sony_wired,stock_wired,offline,announced,paused,clearing,waiting;
    bool stream_failed,decoder_error,active;
    unsigned received,total,start_seek,elapsed,queue_revision;
    int player,index;
    char stream_path[512],message[256];
    struct { int pid; char out[64]; } stream;
    struct { unsigned header_need; } start;
} native;
static struct { bool running; } batch;
static struct {
    uint64_t began;
    bool offline,fixed,balanced;
    int jack;
    unsigned index,revision,duration;
    char id[19],path[512],announcement[96];
} online;
static unsigned headers,launches,failures,wakes,library_starts;
static uint32_t header_result;
static bool wireless,storage_ready,audio_idle,helpers_ready,file_ready,announce_ok;
static const char *song_id="123";
static void native_line(const char *path,char *out,size_t size) {
    (void)path;snprintf(out,size,"/CloudMusic/stream-7-%s.mp3",announce_ok?"42":"999");
}
static bool native_wireless_audio(void) { return wireless; }
static uint32_t sp_header_need(const char *path,uint32_t total) {
    assert(!strcmp(path,native.stream_path)&&total==native.total);headers++;return header_result;
}
static bool online_storage(void) { return storage_ready; }
static bool audio_idle_checked(bool wired) { assert(wired);return audio_idle; }
static int access(const char *path,int mode) {
    assert((!strcmp(path,SC_READER)||!strcmp(path,SC_INDEXER))&&mode==X_OK);
    return helpers_ready?0:-1;
}
static const void *native_song(void) { return &native; }
static const char *nstr(const void *song,const char *key) {
    assert(song==&native&&!strcmp(key,"id"));return song_id;
}
static int nint(const void *song,const char *key) {
    assert(song==&native&&!strcmp(key,"duration"));return 120000;
}
static bool native_id(const char *id) { return !strcmp(id,"123"); }
static bool native_balanced(void) { return false; }
static int sony_jack_kind(bool balanced) { assert(!balanced);return 1; }
static uint64_t now(void) { return 1000; }
static void native_decoder_failure(const char *message) {
    failures++;native.waiting=false;native.decoder_error=true;
    snprintf(native.message,sizeof(native.message),"%s",message);
}
static int lstat(const char *path,struct stat *st) {
    assert(!strcmp(path,native.stream_path));
    st->st_mode=1;st->st_size=native.total;return file_ready?0:-1;
}
static int library_open(const char *path) {
    assert(!strcmp(path,native.stream_path));return file_ready?7:-1;
}
static void close(int fd) { assert(fd==7); }
static void native_wake(bool active) { assert(active);wakes++; }
static bool decoder_launch(void) { launches++;return true; }
static void sony_prepare_file(int progress) { (void)progress;library_starts++; }
'''

CASES = r'''
static void setup(void) {
    memset(&native,0,sizeof(native));memset(&online,0,sizeof(online));
    memset(&batch,0,sizeof(batch));
    native.stock_wired=native.waiting=native.active=true;
    native.received=32768;native.total=1048576;native.stream.pid=42;
    strcpy(native.stream_path,NCACHE "/stream-7-42.mp3");
    strcpy(native.stream.out,"producer");native.queue_revision=7;
    headers=launches=failures=wakes=library_starts=0;header_result=0;
    storage_ready=audio_idle=helpers_ready=file_ready=announce_ok=true;
    wireless=false;
}
static void complete(void) { native.stream.pid=0;native.received=native.total; }
static void gated_input(void) {
    setup();announce_ok=false;native_try_decoder(0);
    assert(!online.began&&!headers&&!launches&&!failures&&native.waiting);
    setup();file_ready=false;native_try_decoder(0);
    assert(!online.began&&!headers&&!launches&&!failures&&native.waiting);
    setup();native.sony_wired=true;native_try_decoder(0);
    assert(library_starts==1&&!online.began&&!headers&&!launches);
}
static void noncatalog_routes(void) {
    setup();native.stock_wired=false;wireless=true;native_try_decoder(0);
    assert(!online.began&&!headers&&launches==1&&!failures);
    setup();native.start_seek=native.elapsed=30000;native_try_decoder(0);
#ifdef ZX_STOCK_DIRECT
    assert(!online.began&&!headers&&!launches&&native.waiting);
#else
    assert(launches==1&&!online.began);
#endif
    setup();native.start_seek=native.elapsed=30000;complete();native_try_decoder(1);
    assert(launches==1&&!online.began&&!headers&&!failures);
}
static void advancing_download(bool complete_file) {
    struct playback_session session={0};
    for(unsigned t=0;t<=210000;t+=30000) {
        bool stalled=playback_stalled_for_source(&session,1000+t,PB_STARTING,0,
                                                 65536+t,complete_file);
        assert(stalled==(!complete_file&&t>=PB_START_LIMIT));
    }
    /* Completion wait must still stop after 60 seconds without new bytes. */
    playback_reset(&session);
    assert(!playback_stalled_for_source(&session,1000,PB_STARTING,0,65536,complete_file));
    assert(!playback_stalled_for_source(&session,60999,PB_STARTING,0,65536,complete_file));
    assert(playback_stalled_for_source(&session,61000,PB_STARTING,0,65536,complete_file));
    playback_reset(&session);
    assert(!playback_stalled_for_source(&session,1000,PB_PLAYING,1000,65536,complete_file));
    assert(playback_stalled_for_source(&session,31000,PB_PLAYING,1000,65536,complete_file));
}
static void watchdog_route_classification(void) {
    setup();native.sony_wired=true;assert(complete_file_policy());
    advancing_download(complete_file_policy());
    setup();
#if defined(ZX_STOCK_DIRECT) && !defined(ZX_SONY_CATALOG_LAB)
    assert(complete_file_policy());
#else
    assert(!complete_file_policy());
#endif
    advancing_download(complete_file_policy());
    setup();native.start_seek=native.elapsed=30000;
#ifdef ZX_STOCK_DIRECT
    assert(complete_file_policy());
#else
    assert(!complete_file_policy());
#endif
    advancing_download(complete_file_policy());
    setup();native.stock_wired=false;wireless=true;assert(!complete_file_policy());
    setup();native.offline=true;assert(!complete_file_policy());
#ifdef ZX_SONY_CATALOG_LAB
    setup();batch.running=true;assert(complete_file_policy());
    setup();native.clearing=true;assert(complete_file_policy());
    setup();native.player=43;assert(complete_file_policy());
    setup();wireless=true;assert(complete_file_policy());
    setup();native.paused=true;assert(!complete_file_policy());
#endif
}
#ifdef ZX_SONY_CATALOG_LAB
static void partial_enters_validated_catalog(void) {
    setup();native_try_decoder(0);
    assert(online.began==1000&&!online.fixed&&headers==1);
    assert(!launches&&!failures&&native.waiting&&native.announced);
}
static void header_publication_controls_admission(void) {
    setup();native.received=16384;header_result=65536;native_try_decoder(0);
    assert(headers==1&&!online.began&&!launches&&native.start.header_need==65536);
    native.received=32768;native_try_decoder(0);
    assert(headers==1&&!online.began&&!launches);
    native.received=65536;header_result=0;native_try_decoder(0);
    assert(headers==2&&online.began&&!launches&&!failures);
    setup();header_result=UINT32_MAX;native_try_decoder(0);
    assert(headers==1&&failures==1&&!online.began&&!launches);
}
static void validation_failures_never_fall_through(void) {
    setup();helpers_ready=false;native_try_decoder(0);
    assert(headers==1&&failures==1&&!online.began&&!launches);
    setup();storage_ready=false;native_try_decoder(0);
    assert(headers==1&&failures==1&&!online.began&&!launches);
    setup();native.paused=true;native_try_decoder(0);
    assert(!headers&&!failures&&!online.began&&!launches&&native.waiting);
    setup();batch.running=true;native_try_decoder(0);
    assert(!headers&&!failures&&!online.began&&!launches&&native.waiting);
}
static void producer_and_complete_file(void) {
    setup();native.received=native.total;native_try_decoder(0);
    assert(!headers&&!launches&&!online.began&&!failures);
    native_try_decoder(1);
    assert(!headers&&!launches&&!online.began&&!failures);
    native.stream.pid=0;native_try_decoder(1);
    assert(online.began&&online.fixed&&!headers&&!launches&&!failures);
    setup();native.offline=true;complete();native_try_decoder(1);
    assert(online.began&&online.fixed&&online.offline&&!launches&&!failures);
}
#else
static void ordinary_file_guard(void) {
    setup();native_try_decoder(0);
#ifdef ZX_STOCK_DIRECT
    assert(!launches&&native.waiting);
    native.received=native.total;native_try_decoder(0);
    assert(!launches&&native.waiting);
#else
    assert(launches==1);
#endif
    assert(!headers&&!online.began&&!failures);
    setup();complete();native_try_decoder(1);
    assert(launches==1&&!online.began&&!headers&&!failures);
}
#endif
int main(void) {
#ifdef TEST_WATCHDOG_ONLY
    watchdog_route_classification();
#else
    gated_input();noncatalog_routes();
#ifdef ZX_SONY_CATALOG_LAB
    partial_enters_validated_catalog();header_publication_controls_admission();
    validation_failures_never_fall_through();producer_and_complete_file();
#else
    ordinary_file_guard();
#endif
#endif
    puts("SONY_ONLINE_ROUTE_OK");return 0;
}
'''


class OnlineRoute(unittest.TestCase):
    def test_real_routing_under_build_macros(self):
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
        playback = (NATIVE / "playback_engine.h").read_text(encoding="utf-8")
        lab = (NATIVE / "sony_online_lab.h").read_text(encoding="utf-8")
        code = PRELUDE + '\n#include "stock_route.h"\n'
        diagnostic = (NATIVE / "sony_online_diagnostics.h").read_text(encoding="utf-8")
        code += diagnostic[diagnostic.index("struct so_diagnostic {"):diagnostic.index("\n};") + 3]
        code += "\nstatic struct so_diagnostic online_diagnostic;\n"
        code += "\n#ifdef ZX_SONY_CATALOG_LAB\n" + "\n".join(
            function(lab, name) for name in ("online_busy", "online_begin")) + "\n#endif\n"
        tick = function(playback, "native_playback_tick")
        start = tick.index("    bool complete_file=false;")
        end = tick.index("    if(playback_stalled_for_source", start)
        code += "\nstatic bool complete_file_policy(void) {\n" + tick[start:end]
        code += "\nreturn complete_file;\n}\n"
        code += "\n".join(function(playback, name) for name in
                          ("native_announced", "native_try_decoder")) + CASES
        variants = [("catalog", ["-DZX_STOCK_DIRECT", "-DZX_SONY_CATALOG_LAB"]),
                    ("stock", ["-DZX_STOCK_DIRECT"]), ("library_only", [])]
        variants += [(name + "_watchdog", flags + ["-DTEST_WATCHDOG_ONLY"])
                     for name, flags in list(variants)]
        with tempfile.TemporaryDirectory(prefix="sony-online-route-") as folder:
            source = Path(folder) / "route.c"
            source.write_text(code, encoding="utf-8")
            for name, flags in variants:
                with self.subTest(build=name):
                    exe = Path(folder) / (name + (".exe" if os.name == "nt" else ""))
                    built = subprocess.run(compiler + ["-std=c11", "-O0", "-UNDEBUG",
                        "-DZX_SONY_WIRED", *flags, "-I" + str(NATIVE), str(source), "-o", str(exe)],
                        capture_output=True, text=True, timeout=120)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
                    self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
                    self.assertIn("SONY_ONLINE_ROUTE_OK", ran.stdout)


if __name__ == "__main__":
    unittest.main()
