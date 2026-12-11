"""Run production retry policy and network preference control in a sandbox."""
from pathlib import Path
import subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class Reconnect(unittest.TestCase):
 def test_selected_phone_name_is_persisted_and_bound_to_peer(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);base=p/'bin';state=p/'state';run=p/'run'
   for d in (base,state,run):d.mkdir()
   (base/'ca.pem').touch()
   bb=p/'busybox';bb.write_text('#!/bin/sh\nexec "$@"\n');bb.chmod(0o700)
   ctl=(ROOT/'tools/pan/networkctl.sh').read_text().replace('/system/xbin/busybox',bb.as_posix()).replace('/system/vendor/rockbox-zx300/network',base.as_posix()).replace('/data/rockbox-zx300/network',state.as_posix()).replace('/tmp/zx300-pan-r22',run.as_posix()).replace('/contents/.astrapod-zx300/cloud',(p/'cloud').as_posix())
   script=p/'driver.sh';script.write_text(ctl)
   (run/'scan.log').write_text('device=00:11:22:33:44:55 name=Phone hotspot\ndevice=00:11:22:33:44:66 name=Other\n')
   def select(peer):return subprocess.run(['sh',script.as_posix(),'select',peer],capture_output=True,text=True)
   result=select('00:11:22:33:44:55');self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual((state/'phone-info').read_text().splitlines(),['00:11:22:33:44:55','Phone hotspot'])
   (run/'scan.log').unlink()
   result=select('00:11:22:33:44:55');self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual((state/'phone-info').read_text().splitlines(),['00:11:22:33:44:55','Phone hotspot'])
   result=select('00:11:22:33:44:77');self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual((state/'phone-info').read_text().splitlines(),['00:11:22:33:44:77',''])
   self.assertEqual(select('invalid;address').returncode,2)
   self.assertEqual((state/'phone').read_text().strip(),'00:11:22:33:44:77')
 def test_changing_experimental_headphone_resumes_network(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);base=p/'bin';state=p/'state';run=p/'run'
   for d in (base,state,run):d.mkdir()
   (base/'ca.pem').touch()
   bb=p/'busybox';bb.write_text('#!/bin/sh\nexec "$@"\n');bb.chmod(0o700)
   (base/'networkctl.sh').write_text('#!/bin/sh\necho "$1" >> "'+(p/'calls').as_posix()+'"\n')
   ctl=(ROOT/'tools/pan/networkctl.sh').read_text().replace('/system/xbin/busybox',bb.as_posix()).replace('/system/vendor/rockbox-zx300/network',base.as_posix()).replace('/data/rockbox-zx300/network',state.as_posix()).replace('/tmp/zx300-pan-r22',run.as_posix()).replace('/contents/.astrapod-zx300/cloud',(p/'cloud').as_posix())
   script=p/'driver.sh';script.write_text(ctl)
   (state/'pan-audio').touch();(state/'headphone').write_text('00:11:22:33:44:55')
   (run/'scan.log').write_text('device=00:11:22:33:44:66 name=New headphones\n')
   result=subprocess.run(['sh',script.as_posix(),'select-headphone','00:11:22:33:44:66'],capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual((p/'calls').read_text().splitlines(),['suspend','resume'])
   self.assertEqual((state/'headphone-info').read_text().splitlines(),['00:11:22:33:44:66','New headphones'])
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
 def test_balanced_switch_resumes_existing_pan(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);base=p/'base';state=p/'state';run=p/'run';base.mkdir();state.mkdir();run.mkdir()
   bb=p/'busybox';bb.write_text('#!/bin/sh\nexec "$@"\n');bb.chmod(0o700)
   (state/'pan-audio').touch();(state/'autoconnect').touch()
   child=base/'networkctl.sh';child.write_text('#!/bin/sh\necho "$1" >> "'+str(p/'calls')+'"\n')
   ctl=(ROOT/'tools/pan/networkctl.sh').read_text().replace('/system/xbin/busybox',str(bb)).replace('/system/vendor/rockbox-zx300/network',str(base)).replace('/data/rockbox-zx300/network',str(state)).replace('/tmp/zx300-pan-r22',str(run)).replace('/contents/.astrapod-zx300/cloud',str(p/'cloud'))
   f=p/'ctl';f.write_text(ctl)
   subprocess.run(['sh',str(f),'audio','balanced'],check=True,capture_output=True)
   self.assertEqual((p/'calls').read_text().splitlines(),['suspend','resume'])
   self.assertTrue((state/'balanced-audio').exists());self.assertTrue((state/'autoconnect').exists());self.assertFalse((state/'pan-audio').exists())
 def test_audio_mode_blocks_background_radio_takeover(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);base=p/'base';state=p/'state';run=p/'run';base.mkdir();state.mkdir();run.mkdir()
   bb=p/'busybox';bb.write_text('#!/bin/sh\nif test "$1" = pidof; then echo 123; else exec "$@"; fi\n');bb.chmod(0o700)
   ctl=(ROOT/'tools/pan/networkctl.sh').read_text().replace('/system/xbin/busybox',str(bb)).replace('/system/vendor/rockbox-zx300/network',str(base)).replace('/data/rockbox-zx300/network',str(state)).replace('/tmp/zx300-pan-r22',str(run)).replace('/contents/.astrapod-zx300/cloud',str(p/'cloud'))
   f=base/'networkctl.sh';f.write_text(ctl)
   def call(*args):return subprocess.run(['sh',str(f),*args],capture_output=True,text=True)
   (state/'autoconnect').touch()
   self.assertEqual(call('audio','bluetooth').returncode,0)
   self.assertTrue((state/'sony-audio').exists());self.assertFalse((state/'autoconnect').exists())
   # Missing experimental backend must not tear down the working Sony mode.
   self.assertEqual(call('audio','pan-bluetooth').returncode,5)
   self.assertTrue((state/'sony-audio').exists());self.assertFalse((state/'pan-audio').exists())
   self.assertEqual(call('select-headphone','bad;address').returncode,2)
   self.assertFalse((state/'headphone').exists())
   (state/'phone').write_text('00:11:22:33:44:55')
   self.assertEqual(call('select-headphone','00:11:22:33:44:55').returncode,2)
   (run/'scan.log').write_text('device=00:11:22:33:44:66 name=HUAWEI FreeBuds 5\n')
   self.assertEqual(call('select-headphone','00:11:22:33:44:66').returncode,0)
   self.assertEqual((state/'headphone').read_text().strip(),'00:11:22:33:44:66')
   self.assertEqual((state/'headphone-info').read_text().splitlines(),['00:11:22:33:44:66','HUAWEI FreeBuds 5'])
   # Reselecting the same device must not suspend a working PAN session.
   (state/'pan-audio').touch();(run/'lock').mkdir()
   self.assertEqual(call('select-headphone','00:11:22:33:44:66').returncode,0)
   (run/'lock').rmdir();(state/'pan-audio').unlink()
   for verb in ['resume','connect','scan']:
    result=call(verb);self.assertEqual(result.returncode,5);self.assertIn('sony_audio_active',result.stderr)
   self.assertEqual(call('audio','wired').returncode,0);self.assertFalse((state/'sony-audio').exists())
   self.assertFalse((state/'autoconnect').exists())
   # Wired port selection persists without disabling phone autoconnect.
   (state/'autoconnect').touch()
   self.assertEqual(call('audio','balanced').returncode,0)
   self.assertTrue((state/'balanced-audio').exists());self.assertTrue((state/'autoconnect').exists())
   self.assertFalse((state/'sony-audio').exists());self.assertFalse((state/'pan-audio').exists())
   self.assertEqual(call('audio','invalid').returncode,2);self.assertTrue((state/'balanced-audio').exists())
   self.assertEqual(call('audio','wired').returncode,0);self.assertFalse((state/'balanced-audio').exists())
   # A stale owner cannot be reported as a successful handoff.
   (run/'lock').mkdir();self.assertEqual(call('audio','bluetooth').returncode,3)
if __name__=='__main__':unittest.main()
