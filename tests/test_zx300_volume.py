"""Compile the actual ZX300 volume entry point against recording ALSA stubs."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class VolumeIndexTests(unittest.TestCase):
    def test_native_index_and_balance(self):
        source = (ROOT / 'sources/astrapod/firmware/target/hosted/sonynwz/nwzlinux-codec.c').read_text()
        start = source.index('void audiohw_set_volume(int vol_l, int vol_r)')
        brace = source.index('{', start)
        depth = 1
        end = brace + 1
        while depth:
            depth += (source[end] == '{') - (source[end] == '}')
            end += 1
        body = source[start:end]
        harness = r'''
#include <assert.h>
#include <stdio.h>
#include <math.h>
#define SONY_NWZX300
#define SONY_HAGOROMO
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
#define NWZ_MASTER_VOLUME_MAX 120
#define NWA30_VOLUME_CTL "master volume"
static long hardware;
static int left, right, order;
static long fp_div(long a,long b,int frac) { return (a*(1L<<frac))/b; }
static int factor_to_tenth_db(long ratio) {
    return ratio ? (int)floor(200*log10(ratio/65536.0)+.00001) : -1000;
}
static void pcm_set_mixer_volume(int a,int b) { left=a;right=b;order=1; }
static void alsa_controls_set_ints(const char *n,int count,long *v) {
    (void)n;assert(count==1);assert(order==1);hardware=*v;order=2;
}
'''+body+r'''
int main(void) {
    for(int step=1;step<=120;step++) {
        audiohw_set_volume(step*10,step*10);
        assert(hardware==step);assert(left==0 && right==0);
    }
    audiohw_set_volume(0,0);assert(hardware==0 && left==-1000 && right==-1000);
    audiohw_set_volume(-340,-340);assert(hardware==0);
    audiohw_set_volume(2000,2000);assert(hardware==120);
    audiohw_set_volume(120,240);assert(hardware==24 && left==-61 && right==0);
    audiohw_set_volume(240,0);assert(hardware==24 && right==-1000);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path/'volume.c').write_text(harness)
            subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', str(path/'volume.c'), '-lm', '-o', str(path/'test')], check=True, capture_output=True)
            subprocess.run([str(path/'test')], check=True, capture_output=True)


if __name__ == '__main__':
    unittest.main()
