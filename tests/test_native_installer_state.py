import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class NativeStateTests(unittest.TestCase):
    def test_native_state_requires_receipt_and_never_repeats_activation(self):
        header = ROOT/'installer/native/state.h'
        self.assertTrue(header.exists(), 'Native updater state machine missing')
        compiler = os.environ.get('ZX300_TEST_CC')
        self.assertTrue(compiler, 'Set ZX300_TEST_CC to the local C compiler')
        code = r'''
#include <assert.h>
#include "state.h"
int main(void) {
  rx_state s = RX_IDLE;
  assert(rx_step(&s, RX_CLICK_INSTALL) == RX_REFUSE);
  assert(rx_step(&s, RX_PACKAGE_AND_DEVICE_OK) == RX_ENABLE_INSTALL);
  assert(rx_step(&s, RX_PACKAGE_AND_DEVICE_OK) == RX_ENABLE_INSTALL);
  assert(rx_step(&s, RX_CLICK_INSTALL) == RX_STAGE);
  assert(rx_step(&s, RX_CLICK_INSTALL) == RX_REFUSE);
  assert(rx_step(&s, RX_STAGED_VERIFIED) == RX_PERSIST_REQUEST);
  assert(rx_step(&s, RX_REQUEST_PERSISTED) == RX_TRIGGER_ONCE);
  assert(rx_step(&s, RX_REQUEST_PERSISTED) == RX_REFUSE);
  assert(rx_step(&s, RX_USB_GONE) == RX_WAIT);
  assert(rx_step(&s, RX_TRANSPORT_EXITED) == RX_WAIT);
  assert(rx_step(&s, RX_TIMEOUT) == RX_WAIT);
  assert(s == RX_WAITING);
  assert(rx_step(&s, RX_FOREIGN_RECEIPT) == RX_REFUSE);
  assert(s == RX_WAITING);
  assert(rx_step(&s, RX_VERIFIED_RECEIPT) == RX_SHOW_SUCCESS);
  assert(rx_step(&s, RX_CLICK_INSTALL) == RX_REFUSE);
  s = RX_WAITING;
  assert(rx_step(&s, RX_CLICK_INSTALL) == RX_REFUSE);
  assert(rx_step(&s, RX_DEVICE_FAILED) == RX_SHOW_FAILURE);
  assert(rx_step(&s, RX_CLICK_INSTALL) == RX_REFUSE);
  s = RX_STAGING;
  assert(rx_step(&s, RX_DEVICE_CHANGED) == RX_SHOW_FAILURE);
  assert(rx_step(&s, RX_STAGED_VERIFIED) == RX_REFUSE);
  return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix='rx-native-state-') as tmp:
            src=Path(tmp)/'test.c'; exe=Path(tmp)/'test.exe'; src.write_text(code)
            args=[compiler] + (['cc'] if 'zig' in Path(compiler).name else [])
            subprocess.run(args+['-Wall','-Wextra','-Werror','-I',str(header.parent),str(src),'-o',str(exe)],check=True,timeout=120)
            subprocess.run([str(exe)],check=True,timeout=15)


if __name__ == '__main__': unittest.main()
