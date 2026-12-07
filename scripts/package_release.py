#!/usr/bin/env python3
"""Build release attachments exclusively from reviewed tracked files."""
from pathlib import Path
import hashlib,subprocess,sys,zipfile
root=Path(__file__).resolve().parents[1];dist=root/'dist';dist.mkdir(exist_ok=True)
subprocess.run([sys.executable,str(root/'scripts/audit_public.py')],check=True)
subprocess.run(['git','diff','--exit-code','HEAD','--','.'],cwd=root,check=True,stdout=subprocess.DEVNULL)
subprocess.run([sys.executable,str(root/'scripts/package_ui.py')],check=True)
version='0.1.0-preview.1'
files=subprocess.check_output(['git','ls-files','-z'],cwd=root).decode().split('\0')
archive=dist/f'zx300-remix-tools-{version}.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
 for n in filter(None,files):
  if n in ('README.md','LICENSE') or n.startswith(('installer/','docs/INSTALL','docs/VALIDATION')):
   z.write(root/n,n)
source=dist/f'zx300-remix-source-{version}.zip'
subprocess.run(['git','archive','--format=zip','--output',str(source),'HEAD'],cwd=root,check=True)
assets=[source,archive,dist/f'zx300-remix-ui-{version}.zip']
(dist/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in assets))
for p in assets:
 with zipfile.ZipFile(p) as z:
  if z.testzip() is not None:raise SystemExit('Corrupt ZIP: '+p.name)
 print(p.name,p.stat().st_size)
