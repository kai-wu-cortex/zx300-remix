#!/usr/bin/env python3
"""Exercise the production networkctl scan ownership/restore with a fake radio."""
import os, subprocess, tempfile, threading, time
from pathlib import Path
source=Path(__file__).resolve().parents[2]/'pan/networkctl.sh'
for failure in (False, True):
 with tempfile.TemporaryDirectory() as d:
  p=Path(d);base=p/'base';root=p/'root';state=p/'state'
  for q in (base,root,state):q.mkdir()
  busy=p/'busybox';busy.write_text('#!/bin/sh\ncase "$1" in setsid) shift; exec "$@";; sleep|usleep) sleep 0.01;; *) exec "$@";; esac\n');busy.chmod(0o755)
  script=source.read_text().replace('B=/system/xbin/busybox',f'B={busy}').replace('BASE=/system/vendor/rockbox-zx300/network',f'BASE={base}').replace('STATE=/data/rockbox-zx300/network',f'STATE={state}').replace('ROOT=/tmp/zx300-pan-r22',f'ROOT={root}').replace('/contents/.astrapod-zx300/cloud',str(p/'cloud'))
  (base/'networkctl.sh').write_text(script)
  (base/'state').write_text('#!/bin/sh\nexit 0\n');(base/'state').chmod(0o755)
  (base/'service.sh').write_text(f'''#!/bin/sh
if [ "$1" = scan ]; then
 test ! -d '{root}/lock' || exit 42
 echo 'AA:BB:CC:DD:EE:FF name=Redmi 9'
 exit {4 if failure else 0}
fi
mkdir '{root}/lock'
mkdir -p '{root}/session-resumed'
printf connect > '{root}/session-resumed/mode'
echo '{root}/session-resumed' > '{root}/active'
echo resumed >> '{p}/events'
''')
  (state/'autoconnect').touch();(state/'phone').write_text('11:22:33:44:55:66\n')
  old=root/'session-original';old.mkdir();(old/'mode').write_text('connect');(old/'wake-owned').touch();(root/'lock').mkdir();(root/'active').write_text(str(old))
  stop=threading.Event()
  def radio():
   while not stop.wait(.002):
    if (old/'stop').exists():
     (root/'lock').rmdir();(root/'active').unlink();return
  t=threading.Thread(target=radio);t.start()
  result=subprocess.run(['sh',str(base/'networkctl.sh'),'scan'],capture_output=True,text=True,timeout=5)
  stop.set();t.join()
  assert result.returncode==(4 if failure else 0),(result.returncode,result.stderr)
  assert 'name=Redmi 9' in result.stdout
  assert (p/'events').read_text().strip()=='resumed'
  assert (root/'lock').is_dir()
  assert (state/'phone').read_text()=='11:22:33:44:55:66\n'
print('scan: graceful handoff, discovery output, restore after success/failure, saved phone preserved: passed')
