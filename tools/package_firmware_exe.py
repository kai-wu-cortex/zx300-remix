"""Package an existing schema-2 candidate; never overwrite an earlier EXE."""
import argparse,hashlib,json,subprocess,tempfile,zipfile
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();source=args.source.resolve();output=args.output.resolve()
    if output.exists():raise ValueError('Preserve existing EXE; choose a new output path')
    manifest=json.loads((source/'bundle/manifest.json').read_text())
    package=json.loads((source/'bundle/package.json').read_text())
    if manifest['schema']!=2:raise ValueError('Recovery-aware schema 2 required')
    required={'manifest.json','engine.sh','rollback.sh','admit.sh','update.sh','NW_WM_FW.UPG'}
    if set(package['files'])!=required:raise ValueError('Unexpected package inventory')
    for n,h in package['files'].items():
        if hashlib.sha256((source/'bundle'/n).read_bytes()).hexdigest()!=h:raise ValueError('Bundle changed: '+n)
    repo=Path(__file__).resolve().parents[1]
    for n in ('host.py','reconcile.py'):
        if (source/n).read_bytes()!=(repo/'installer/firmware'/n).read_bytes():raise ValueError('Stale coordinator: '+n)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='fw-exe-',dir=output.parent) as temp:
        temp=Path(temp);archive=temp/'payload.zip'
        # Explicit input roots exclude original-file backups, payload sources,
        # accounts, logs and transaction journals from the distributable.
        files=[source/'host.py',source/'reconcile.py']
        for root in ('bundle','runtime'):
            files.extend(p for p in (source/root).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in sorted(files):
                if f.is_symlink() or not f.resolve().is_relative_to(source):raise ValueError('Unsafe source member')
                z.write(f,f.relative_to(source).as_posix())
        digest=hashlib.sha256(archive.read_bytes()).hexdigest()
        cs=(repo/'installer/firmware/Launcher.cs').read_text().replace('PAYLOAD_SHA256',digest).replace('PACKAGE_ID',manifest['id'])
        generated=temp/'Launcher.cs';generated.write_text(cs,encoding='utf-8')
        built=temp/'candidate.exe'
        subprocess.run(['C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe','/nologo','/target:exe','/platform:anycpu','/optimize+',
                        '/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll',
                        '/resource:'+str(archive)+',payload.zip','/out:'+str(built),str(generated)],check=True)
        with output.open('xb') as target:target.write(built.read_bytes())
    print(json.dumps({'exe':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'bytes':output.stat().st_size,'transaction':manifest['id'],'flashed':False},indent=2))
if __name__=='__main__':main()
