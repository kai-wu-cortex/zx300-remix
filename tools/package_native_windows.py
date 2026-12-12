"""Build the native Chinese Windows updater; never run or activate it."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCSI_SHA = '71893c46299d0465cad41c8dcd4fcf630e003e578648b32512760ef4a43e284a'


def sha(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def build(zig, output, package=None, scsi=None):
    output=Path(output).absolute()
    if output.exists(): raise ValueError('Refusing to replace an existing EXE')
    args=[str(zig),'cc','-target','x86-windows.win7-gnu','-Os','-Wall','-Wextra','-Werror',
          '-DUNICODE','-D_UNICODE',str(ROOT/'installer/native/windows.c'),
          '-isystem',str(Path(zig).parent/'lib/libc/include/any-windows-any'),
          '-nostdlib','-ffreestanding','-fno-builtin','-Wl,--entry,rx_entry',
          '-Wl,--subsystem,windows','-Wl,--major-subsystem-version,6','-Wl,--minor-subsystem-version,1',
          '-luser32','-lgdi32','-lcomctl32','-lshell32','-ladvapi32','-lkernel32']
    with tempfile.TemporaryDirectory(prefix='rx-package-') as tmp:
        tmp=Path(tmp)
        level='asInvoker'
        resources=[]
        if package is not None:
            from sony_upg import HARD_MAX_SIZE
            from native_recovery import verify_built_package
            package=Path(package).absolute()
            spec=verify_built_package(package)
            if spec.get('schema')!=1 or spec.get('route')!='self-contained-native' or spec.get('completion')!='RXR1':
                raise ValueError('Not a self-contained native firmware package')
            for name in ('id','upg_sha256','manifest_sha256'):
                if not re.fullmatch('[0-9a-f]{'+('16' if name=='id' else '64')+'}',spec.get(name,'')):
                    raise ValueError('Invalid package identity')
            if spec.get('model_id')!='0x23000004': raise ValueError('Unvalidated physical model profile')
            for field in ('usb_serial_sha256','superseded_upg_sha256'):
                if spec.get(field) and not re.fullmatch('[0-9a-f]{64}',spec[field]): raise ValueError('Invalid binding')
            for field in ('space_skip_bytes','space_full_bytes'):
                if type(spec.get(field)) is not int or not 64*1024**2 <= spec[field] <= 16*1024**3:
                    raise ValueError('Invalid space admission limit')
            upg=package/'NW_WM_FW.UPG'
            if upg.is_symlink() or not upg.is_file() or upg.stat().st_size>HARD_MAX_SIZE or sha(upg)!=spec['upg_sha256']:
                raise ValueError('UPG hash/type mismatch')
            if not scsi or Path(scsi).is_symlink() or sha(scsi)!=SCSI_SHA: raise ValueError('Unrecognized native USB helper')
            header=tmp/'package.h'
            defines={'RX_PACKAGE_READY':'1','RX_PACKAGE_ID':json.dumps(spec['id']),
                     'RX_PACKAGE_SHA':json.dumps(spec['upg_sha256']),
                     'RX_MANIFEST_SHA':json.dumps(spec['manifest_sha256']),
                     'RX_MODEL':json.dumps(spec['model_id']),
                     'RX_USB_SHA':json.dumps(spec.get('usb_serial_sha256','')),
                     'RX_SUPERSEDED_SHA':json.dumps(spec.get('superseded_upg_sha256','')),
                     'RX_NEED_SKIP':str(spec['space_skip_bytes'])+'ULL',
                     'RX_NEED_FULL':str(spec['space_full_bytes'])+'ULL'}
            header.write_text(''.join('#define '+k+' '+v+'\n' for k,v in defines.items()),encoding='ascii')
            args+=['-DRX_PACKAGE_HEADER="'+header.as_posix()+'"']
            resources=[(101,upg),(102,Path(scsi).absolute())]
            level='requireAdministrator'
        manifest=tmp/'app.manifest'
        manifest.write_text('''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
<assemblyIdentity version="0.5.6.0" processorArchitecture="x86" name="ZX300.Remix.Installer" type="win32"/>
<description>ZX300 Remix Windows Installer</description>
<trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges><requestedExecutionLevel level="'''+level+'''" uiAccess="false"/></requestedPrivileges></security></trustInfo>
<dependency><dependentAssembly><assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0" processorArchitecture="x86" publicKeyToken="6595b64144ccf1df" language="*"/></dependentAssembly></dependency>
<compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application><supportedOS Id="{35138b9a-5d96-4fbd-8e2d-a2440225f93a}"/></application></compatibility>
</assembly>''',encoding='utf-8')
        rc=tmp/'bundle.rc'
        rc.write_text('1 24 "'+manifest.as_posix()+'"\n'+''.join(str(i)+' RCDATA "'+p.as_posix()+'"\n' for i,p in resources),encoding='utf-8')
        resource=tmp/'bundle.obj'
        subprocess.run([str(zig),'rc','/:target','x86','/:output-format','coff','/fo',str(resource),str(rc)],check=True,timeout=180)
        subprocess.run(args+[str(resource),'-o',str(output)],check=True,timeout=240)
    from native_pe import check
    dependencies=check(output)
    return {'exe':str(output),'sha256':sha(output),'flashable_payload_embedded':package is not None,
            'target':'Windows 7 SP1 x64 (x86 native process)','windows7_tested':False,
            'device_access':False,'pe':dependencies}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--zig',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--package',type=Path);p.add_argument('--scsi',type=Path)
    a=p.parse_args();print(json.dumps(build(a.zig,a.out,a.package,a.scsi),ensure_ascii=False,indent=2))
