"""Build native .NET Framework UI and stage pinned WBRt read-only components."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'installer'))
from first_install.archive import download, file_sha


def stage_gui(stage, cache):
    source = ROOT/'installer/windows'
    target = stage/'ZX300-Remix-Installer.exe'
    if sys.platform == 'win32':
        compiler = Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        args = [str(compiler), '/nologo', '/target:winexe', '/platform:x64', '/optimize+', '/codepage:65001',
                '/reference:System.Windows.Forms.dll', '/reference:System.Drawing.dll', '/reference:System.Web.Extensions.dll',
                '/win32manifest:'+str(source/'ZX300Installer.manifest'), '/out:'+str(target), str(source/'ZX300Installer.cs')]
        subprocess.run(args, check=True)
    else:
        compiler = shutil.which('mcs')
        args = ['-target:winexe','-platform:x64','-optimize+','-r:System.Windows.Forms','-r:System.Drawing','-r:System.Web.Extensions']
        if compiler:
            subprocess.run([compiler]+args+['-win32manifest:'+str(source/'ZX300Installer.manifest'), '-out:'+str(target),str(source/'ZX300Installer.cs')],check=True)
        else:
            # Cross-build only; release CI also compiles and runs on real Windows.
            container = os.environ.get('ZX300_BUILD_CONTAINER','zx300-build-env')
            remote='/tmp/zx300-gui-build'
            subprocess.run(['docker','exec',container,'mkdir','-p',remote],check=True)
            for name in ('ZX300Installer.cs','ZX300Installer.manifest'):
                subprocess.run(['docker','cp',str(source/name),container+':'+remote+'/'+name],check=True)
            subprocess.run(['docker','exec',container,'mcs']+args+['-win32manifest:'+remote+'/ZX300Installer.manifest','-out:'+remote+'/ZX300-Remix-Installer.exe',remote+'/ZX300Installer.cs'],check=True)
            subprocess.run(['docker','cp',container+':'+remote+'/ZX300-Remix-Installer.exe',str(target)],check=True)
    lock=json.loads((source/'backup.lock.json').read_text())
    archive=download(lock['url'],lock['sha256'],cache)
    seven=shutil.which('7zz') or shutil.which('7z')
    if not seven: raise ValueError('Build requires 7-Zip; end users do not need it')
    with tempfile.TemporaryDirectory(prefix='zx300-backup-tools-') as tmp:
        subprocess.run([seven,'x','-y','-o'+tmp,str(archive)],check=True,stdout=subprocess.DEVNULL)
        dest=stage/'runtime/backup';dest.mkdir(parents=True)
        for name,digest in lock['members'].items():
            path=Path(tmp)/'$PLUGINSDIR'/name
            if not path.is_file() or file_sha(path)!=digest:raise ValueError('Backup component hash mismatch: '+name)
            shutil.copyfile(path,dest/name)
    return lock
