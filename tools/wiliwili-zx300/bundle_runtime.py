#!/usr/bin/env python3
"""Resolve ARM DT_NEEDED into an isolated runtime. Run in the build container."""
from pathlib import Path
import subprocess, re, shutil, json, hashlib, os
root=Path(__file__).resolve().parents[2];sysroot=Path('/opt/wiliwili-sysroot');out=root/'build/wiliwili-zx300/runtime'
lib=out/'lib';lib.mkdir(parents=True,exist_ok=True)
exe=Path(os.environ.get('WILIWILI_BUILD','/opt/wiliwili-build'))/'wiliwili'
if not exe.exists():raise SystemExit('Build wiliwili first')
shutil.copy2(exe,out/'wiliwili')
search=[sysroot/'lib/arm-linux-gnueabihf',sysroot/'usr/lib/arm-linux-gnueabihf',Path('/usr/arm-linux-gnueabihf/lib')]
search += sorted((sysroot/'usr/lib/arm-linux-gnueabihf').glob('samba'))
search += sorted((sysroot/'usr/lib/arm-linux-gnueabihf').glob('pulseaudio'))
pending=[exe];copied={};missing=set()
def resolve(p):
 seen=set()
 while p.is_symlink():
  if p in seen:raise RuntimeError('Symlink loop: '+str(p))
  seen.add(p);t=Path(os.readlink(p));p=sysroot/str(t).lstrip('/') if t.is_absolute() else p.parent/t
 return p
# glibc loads NSS modules at runtime; DT_NEEDED cannot discover these.
for name in ['libnss_dns.so.2', 'libnss_files.so.2']:
 src=resolve(sysroot/'lib/arm-linux-gnueabihf'/name)
 shutil.copy2(src,lib/name)
 copied[name]={'sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'source':str(src)}
 pending.append(src)
while pending:
 f=pending.pop();header=subprocess.check_output(['arm-linux-gnueabihf-readelf','-h',str(f)],text=True)
 if 'ELF32' not in header or not re.search(r'Machine:\s+ARM',header):raise SystemExit('Wrong runtime architecture: '+str(f))
 info=subprocess.check_output(['arm-linux-gnueabihf-readelf','-d',str(f)],text=True)
 for name in re.findall(r'\(NEEDED\).*?\[(.*?)\]',info):
  if name in copied:continue
  src=next((resolve(d/name) for d in search if (d/name).is_file() or (d/name).is_symlink()),None)
  if src is None or not src.is_file():missing.add(name);continue
  shutil.copy2(src,lib/name);copied[name]={'sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'source':str(src)};pending.append(src)
if missing:raise SystemExit('Missing runtime dependencies: '+', '.join(sorted(missing)))
loader=resolve(sysroot/'lib/arm-linux-gnueabihf/ld-linux-armhf.so.3')
shutil.copy2(loader,out/'ld-linux-armhf.so.3')
shutil.copytree(root/'sources/wiliwili/resources',out/'resources',dirs_exist_ok=True)
shutil.copy2('/etc/ssl/certs/ca-certificates.crt',out/'ca.pem')
shutil.copy2(root/'tools/wiliwili-zx300/alsa.conf',out/'alsa.conf')
licenses=out/'licenses';licenses.mkdir(exist_ok=True)
for package in (sysroot/'usr/share/doc').glob('*'):
 copyright_file=package/'copyright'
 if copyright_file.is_file():shutil.copy2(copyright_file,licenses/(package.name+'.copyright'))
for project in ['wiliwili', 'wiliwili/library/borealis', 'wiliwili/library/borealis/library/lib/extern/SDL', 'wiliwili/library/cpr', 'wiliwili/library/libpdr', 'wiliwili/library/lunasvg', 'wiliwili/library/QR-Code-generator', 'wiliwili/library/pystring']:
 src=root/'sources'/project
 for pattern in ['LICENSE*','COPYING*']:
  for f in src.glob(pattern):
   if f.is_file():shutil.copy2(f,licenses/(project.replace('/','_')+'_'+f.name))
(out/'libraries.json').write_text(json.dumps(copied,indent=2))
print('Bundled',len(copied),'ARM libraries; runtime',out)
