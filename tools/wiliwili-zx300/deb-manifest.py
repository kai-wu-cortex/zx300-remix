#!/usr/bin/env python3
"""Record pinned dependency archives and retain package copyright notices."""
from pathlib import Path
import subprocess, hashlib, json, tarfile
root=Path('/work/build/wiliwili-zx300');licenses=root/'runtime/licenses/debian'
licenses.mkdir(parents=True,exist_ok=True);packages=[]
for deb in sorted((root/'debs').glob('*.deb')):
 fields=subprocess.check_output(['dpkg-deb','-f',str(deb),'Package','Version','Architecture','Source'],text=True)
 packages.append({'archive':deb.name,'fields':fields.strip(),'sha256':hashlib.sha256(deb.read_bytes()).hexdigest()})
 p=subprocess.Popen(['dpkg-deb','--fsys-tarfile',str(deb)],stdout=subprocess.PIPE)
 with tarfile.open(fileobj=p.stdout,mode='r|*') as archive:
  for member in archive:
   if member.isfile() and member.name.startswith('./usr/share/doc/') and member.name.endswith('/copyright'):
    data=archive.extractfile(member).read()
    (licenses/(deb.name+'.copyright')).write_bytes(data)
 p.stdout.close()
 if p.wait()!=0:raise RuntimeError('Archive error: '+deb.name)
(root/'dependency-archives.json').write_text(json.dumps(packages,indent=2)+'\n')
print('Recorded',len(packages),'dependency archives')
