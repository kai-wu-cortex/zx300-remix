"""Run the real player admission checks with injected file and process state."""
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
#include <stdio.h>
#include <string.h>
#include "stock_route.h"
#define NCACHE "/fake/cache"
#define NETEASE_MUSIC_ROOT "/fake/music"
struct stat { unsigned st_mode, st_size; };
#define S_ISREG(mode) ((mode) == 1)
static struct {
    bool stock_wired, offline, announced, waiting, stream_failed, active;
    unsigned received;
    char stream_path[512];
    struct { int pid; char out[64]; } stream;
} native;
static bool published, exists;
static int launches, failures, wakes;
static void native_line(const char *path,char *out,size_t n) {
    (void)path;
    snprintf(out,n,"/CloudMusic/stream-7-%s.mp3",published ? "42" : "999");
}
static void native_decoder_failure(const char *s) { assert(*s); failures++; }
static int lstat(const char *path,struct stat *st) {
    assert(!native.offline && !strcmp(path,native.stream_path));
    st->st_mode=1;
    st->st_size=1048576; /* a sparse file can look complete */
    return exists ? 0 : -1;
}
static int library_open(const char *path) {
    assert(native.offline && !strcmp(path,NETEASE_MUSIC_ROOT "/local.mp3"));
    return exists ? 7 : -1;
}
static bool browsing;
static const char *native_song(void){return browsing?native.stream_path:"";}
static const char *nstr(const char *s,const char *field){
    assert(!strcmp(field,"localPath"));return s;
}
static int library_local_open(const char *path,const char *sidecar){
    assert(browsing&&native.offline&&!sidecar&&!strcmp(path,NETEASE_MUSIC_ROOT "/folder/direct.flac"));
    return exists ? 8 : -1;
}
static void close(int fd) { assert(fd==(browsing?8:7)); }
static void native_wake(bool active) { assert(active); wakes++; }
static bool decoder_launch(void) { launches++; return true; }
'''

CASES = r'''
static void reset(void) {
    memset(&native,0,sizeof(native));
    native.waiting=native.stock_wired=native.active=published=exists=true;
    native.received=32768;
    native.stream.pid=42;
    strcpy(native.stream_path,NCACHE "/stream-7-42.mp3");
    launches=failures=wakes=0;
}
static void check_started(void) {
    assert(!native.waiting && native.announced && !native.stream_failed);
    assert(launches==1 && wakes==1 && !failures);
}
int main(void) {
    reset();
    native_try_decoder(0);
#ifdef ZX_STOCK_DIRECT
    assert(native.waiting && !launches && !failures && !wakes);
    native.stream.pid=0;
    native_try_decoder(1);
#endif
    check_started();

    reset();
    native.stock_wired=false;
    native_try_decoder(0);
    check_started();

    reset();
    published=false; /* stale producer announcement */
    native_try_decoder(0);
    assert(native.waiting && !launches && !failures && !wakes);
    native.stream.pid=0;
    native_try_decoder(1);
    assert(!native.waiting && native.stream_failed && failures==1 && !launches && !wakes);

    for(int present=0; present<=1; present++) {
        reset();
        exists=present;
        native.offline=true;
        native.stream.pid=0;
        strcpy(native.stream_path,NETEASE_MUSIC_ROOT "/local.mp3");
        native_try_decoder(1);
        if(present) check_started();
        else assert(native.stream_failed && failures==1 && !launches && !wakes);
    }
    browsing=true;
    for(int present=0;present<=1;present++){
        reset();exists=present;native.offline=true;native.stream.pid=0;
        strcpy(native.stream_path,NETEASE_MUSIC_ROOT "/folder/direct.flac");
        native_try_decoder(1);
        if(present)check_started();
        else assert(native.stream_failed&&failures==1&&!launches&&!wakes);
    }
    puts("PLAYER_ROUTE_OK");
    return 0;
}
'''


class PlayerRoutes(unittest.TestCase):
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
        code = PRELUDE + "\n".join(function(playback, name) for name in
                                   ("native_announced", "native_try_decoder")) + CASES
        variants = [("stock", ["-DZX_STOCK_DIRECT"]), ("software", [])]
        with tempfile.TemporaryDirectory(prefix="player-route-") as folder:
            source = Path(folder) / "route.c"
            source.write_text(code, encoding="utf-8")
            for name, flags in variants:
                with self.subTest(build=name):
                    exe = Path(folder) / (name + (".exe" if os.name == "nt" else ""))
                    built = subprocess.run(compiler + ["-std=c11", "-O0", "-UNDEBUG",
                        *flags, "-I" + str(NATIVE), str(source), "-o", str(exe)],
                        capture_output=True, text=True, timeout=120)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
                    self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
                    self.assertIn("PLAYER_ROUTE_OK", ran.stdout)


if __name__ == "__main__":
    unittest.main()
