"""Replay device-style key sequences against the launcher's sequence detector."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('cc'), 'requires a host C compiler')
class LauncherHotkeyTests(unittest.TestCase):
    def test_press_release_hold_and_repeat(self):
        source = r'''
#include <assert.h>
#include "zx300_hotkey.h"
static void tap(struct hotkey *h, unsigned key, uint64_t ms) {
    hotkey_event(h,key,1,ms); hotkey_event(h,key,0,ms+100);
}
int main(void) {
    struct hotkey h = {0};
    tap(&h,115,100); tap(&h,114,600); tap(&h,115,1100);
    assert(!hotkey_tick(&h,1200));
    tap(&h,114,1600); assert(hotkey_tick(&h,1700));
    assert(!hotkey_tick(&h,1701)); /* only one launch per sequence */
    tap(&h,115,2000); tap(&h,114,2500); tap(&h,115,3000); tap(&h,114,3500);
    assert(!hotkey_tick(&h,3600)); /* debounce while launch is preparing */
    tap(&h,115,7000); tap(&h,114,9000); tap(&h,115,9500); tap(&h,114,10000);
    assert(!hotkey_tick(&h,10100)); /* a long gap resets the sequence */
    h=(struct hotkey){0};
    hotkey_event(&h,115,1,0); hotkey_event(&h,115,2,1000);
    hotkey_event(&h,115,2,2000); hotkey_event(&h,115,0,3000);
    assert(!hotkey_tick(&h,3100)); /* holding one key is not a shortcut */
    h=(struct hotkey){0}; hotkey_event(&h,35,1,0);
    tap(&h,115,100); tap(&h,114,600); tap(&h,115,1100); tap(&h,114,1600);
    assert(!hotkey_tick(&h,1700)); /* HOLD suppresses activation */
    hotkey_event(&h,35,0,2000);
    tap(&h,115,2100); tap(&h,114,2600);
    hotkey_event(&h,115,0x10000,3100); hotkey_event(&h,115,0,3200);
    tap(&h,114,3600); assert(hotkey_tick(&h,3700));
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'test.c').write_text(source)
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I', str(ROOT / 'tools'), str(p / 'test.c'),
                            '-o', str(p / 'test')], check=True)
            subprocess.run([str(p / 'test')], check=True)
