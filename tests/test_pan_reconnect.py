"""Run production retry policy and network preference control in a sandbox."""
from pathlib import Path
import subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class Reconnect(unittest.TestCase):
 def test_pairing_failure_does_not_retry(self):
  s=(ROOT/'tools/pan/network_service.sh').read_text()
  loop=s[s.rindex('retry_delay=2\nwhile'):]
  with tempfile.TemporaryDirectory() as td:
   script='''set -eu
session="$1"
B=bb
bb(){ echo unexpected_retry >&2; exit 99; }
status(){ echo "$1"; }
stop_attempt(){ echo cleaned; }
connect_attempt(){ echo attempt; return 7; }
'''+loop
   r=subprocess.run(['sh','-c',script,'test',td],capture_output=True,text=True)
   self.assertEqual(r.returncode,7)
   self.assertEqual(r.stdout.splitlines(),['attempt','cleaned'])
   self.assertIn('pairing_failed_confirm_on_phone',r.stderr)
 def test_retry_and_stop(self):
  s=(ROOT/'tools/pan/network_service.sh').read_text()
  loop=s[s.rindex('retry_delay=2\nwhile'):]
  with tempfile.TemporaryDirectory() as td:
   script='''set -eu
session="$1"
B=bb
bb(){ case "$1" in sleep) echo "$2" >> "$session/sleeps";; *) command "$@";; esac; }
status(){ echo "$1" >> "$session/status"; }
stop_attempt(){ :; }
attempts=0
connect_attempt(){ attempts=$((attempts+1)); if test "$attempts" -eq 5; then touch "$session/stop"; fi; return 4; }
'''+loop+'\necho "$attempts"\n'
   r=subprocess.run(['sh','-c',script,'test',td],check=True,capture_output=True,text=True)
   self.assertEqual(r.stdout.strip(),'5')
   self.assertEqual(len((Path(td)/'sleeps').read_text().splitlines()),2+4+8+16)
   self.assertEqual((Path(td)/'status').read_text().splitlines(),['reconnecting']*4)
 def test_saved_preference_suspend_and_manual_disconnect(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);base=p/'base';state=p/'state';run=p/'run';base.mkdir();state.mkdir();run.mkdir()
   bb=p/'busybox';bb.write_text('#!/bin/sh\nexec "$@"\n');bb.chmod(0o700)
   ctl=(ROOT/'tools/pan/networkctl.sh').read_text().replace('/system/xbin/busybox',str(bb)).replace('/system/vendor/rockbox-zx300/network',str(base)).replace('/data/rockbox-zx300/network',str(state)).replace('/tmp/zx300-pan-r22',str(run)).replace('/contents/.astrapod-zx300/cloud',str(p/'cloud'))
   f=p/'ctl';f.write_text(ctl)
   def call(cmd):subprocess.run(['sh',str(f),cmd],check=True,capture_output=True)
   call('resume');self.assertFalse((state/'autoconnect').exists())
   (state/'phone').write_text('00:11:22:33:44:55');(run/'lock').mkdir()
   call('connect');self.assertTrue((state/'autoconnect').exists())
   (run/'lock').rmdir()
   call('suspend');self.assertTrue((state/'autoconnect').exists())
   call('disconnect');self.assertFalse((state/'autoconnect').exists())
if __name__=='__main__':unittest.main()
