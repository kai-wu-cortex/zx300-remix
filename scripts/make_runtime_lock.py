#!/usr/bin/env python3
"""Index exact Ubuntu deb members used by an already validated runtime."""
from pathlib import Path
import argparse,sys,json,hashlib,re
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'installer'))
from first_install.archive import deb_data
p=argparse.ArgumentParser();p.add_argument('--runtime',type=Path,required=True);p.add_argument('--debs',type=Path,required=True);p.add_argument('--downloads',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
wanted={}
for f in list((a.runtime/'lib').iterdir())+[a.runtime/'ld-linux-armhf.so.3']:
 if not f.is_file():continue
 h=hashlib.sha256(f.read_bytes()).hexdigest();wanted.setdefault(h,[]).append('contents/.wiliwili-zx300/'+str(f.relative_to(a.runtime)))
lock={'packages':{},'files':{}}
for pkg in json.loads(a.downloads.read_text()):
 path=a.debs/pkg['file']
 if hashlib.sha256(path.read_bytes()).hexdigest()!=pkg['sha256']:raise SystemExit('Bad deb')
 matched=False
 with deb_data(path) as tar:
  for m in tar:
   if not m.isfile() or m.size<1000 or m.size>128*1024*1024:continue
   if '.so' not in m.name and '/ld-' not in m.name:continue
   data=tar.extractfile(m).read();h=hashlib.sha256(data).hexdigest()
   if h not in wanted:continue
   matched=True
   for n in wanted.pop(h):lock['files'][n]={'package':pkg['file'],'member':m.name.lstrip('./'),'sha256':h}
  if matched:
   lock['packages'][pkg['file']]=pkg
   # Preserve the distribution's notices alongside the extracted libraries.
   for m in tar.getmembers():
    if m.isfile() and m.name.endswith('/copyright') and '/usr/share/doc/' in '/'+m.name:
     n='contents/.wiliwili-zx300/licenses/debian/'+re.sub(r'[^A-Za-z0-9._+-]', '_', pkg['file'])+'.copyright'
     data=tar.extractfile(m).read();lock['files'][n]={'package':pkg['file'],'member':m.name.lstrip('./'),'sha256':hashlib.sha256(data).hexdigest()};break
if wanted:raise SystemExit('Unresolved runtime hashes: '+str(list(wanted)))
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(lock,indent=2)+'\n')
print('Locked',len(lock['packages']),'packages,',len(lock['files']),'runtime/notice files')
