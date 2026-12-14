"""Shared, freestanding Windows client build policy. Never accesses a player."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from native_pe import inspect,check

ROOT=Path(__file__).resolve().parents[1]
OS_GUIDS=('{35138b9a-5d96-4fbd-8e2d-a2440225f93a}', # 7
          '{4a2f28e3-53b9-4441-ba9c-d69d4a4a6e38}', # 8
          '{1f676c76-80e1-4239-95bb-83d0f6d0da78}', # 8.1
          '{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}') # 10 and 11
TARGETS=('7 SP1','8','8.1','10','11')
SYSTEM_DLLS=set('''advapi32 cabinet comctl32 crypt32 gdi32 gdiplus hid imm32 kernel32
    msimg32 msvcrt ole32 oleacc oleaut32 oledlg psapi rpcrt4 setupapi shell32 shlwapi
    user32 uxtheme version winmm wintrust'''.split())
SYSTEM_DLLS={name+'.dll' for name in SYSTEM_DLLS}|{'winspool.drv'}
PRIVATE={'msvcp100.dll','msvcr100.dll'}

def manifest(variant,elevated):
    if variant not in ('Installer','SonyBridge','Router','HostCheck','PortableHost'):raise ValueError('Unknown Windows entry')
    if (variant in ('HostCheck','PortableHost') and elevated) or (variant in ('SonyBridge','Router') and not elevated):
        raise ValueError('Unexpected privilege policy')
    controls='' if variant!='Installer' else (
        '<dependency><dependentAssembly><assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" '
        'version="6.0.0.0" processorArchitecture="x86" publicKeyToken="6595b64144ccf1df" '
        'language="*"/></dependentAssembly></dependency>')
    level='requireAdministrator' if elevated else 'asInvoker'
    app_version='1.1.1.0' if variant=='PortableHost' else '0.5.6.0'
    supported=''.join(f'<supportedOS Id="{guid}"/>' for guid in OS_GUIDS)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
<assemblyIdentity version="{app_version}" processorArchitecture="x86" name="ZX300.Remix.{variant}" type="win32"/>
<trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges><requestedExecutionLevel level="{level}" uiAccess="false"/></requestedPrivileges></security></trustInfo>
{controls}
<compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application>{supported}</application></compatibility>
</assembly>'''

def compiler(zig,source):
    zig=Path(zig).resolve()
    return [str(zig),'cc','-target','x86-windows.win7-gnu','-Os','-Wall','-Wextra','-Werror',
            '-DUNICODE','-D_UNICODE','-D_WIN32_WINNT=0x0601','-DWINVER=0x0601',
            '-isystem',str(zig.parent/'lib/libc/include/any-windows-any'),str(ROOT/'installer/native'/source),
            '-nostdlib','-ffreestanding','-fno-builtin','-ffunction-sections','-fdata-sections',
            '-Wl,--gc-sections','-Wl,--entry,rx_entry','-Wl,--subsystem,windows',
            '-Wl,--major-subsystem-version,6','-Wl,--minor-subsystem-version,1',
            '-luser32','-lgdi32','-lcomctl32','-lshell32','-ladvapi32','-lkernel32']

def resources(zig,tmp,variant,elevated,files=()):
    xml=tmp/'app.manifest'
    xml.write_text(manifest(variant,elevated),encoding='utf-8')
    rc=tmp/'bundle.rc';obj=tmp/'bundle.obj'
    rc.write_text('1 24 "'+xml.as_posix()+'"\n'+''.join(
        f'{i} RCDATA "{Path(p).absolute().as_posix()}"\n' for i,p in files),encoding='utf-8')
    subprocess.run([str(zig),'rc','/:target','x86','/:output-format','coff','/fo',str(obj),str(rc)],
                   check=True,timeout=180)
    return str(obj)

def requirements(files):
    """Only called with verified Sony 2.02 files and the pinned USB utility."""
    symbols={};report={}
    for name,path in files.items():
        pe=inspect(path)
        if pe['clr'] or pe['subsystem_version']>[6,1] or not pe['imports']:
            raise ValueError('Incompatible executable: '+name)
        if pe['subsystem']!=(3 if name=='scsitool.exe' else 2):
            raise ValueError('Unexpected subsystem: '+name)
        for table in (pe['symbols'],pe['delayed_symbols']):
            for dll,names in table.items():
                if dll in PRIVATE and 'Data/App/'+dll in files:continue
                if dll not in SYSTEM_DLLS:raise ValueError('Unresolved dependency: '+dll)
                if any(not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*|#[1-9][0-9]{0,4}',s) for s in names):
                    raise ValueError('Unexpected import name: '+dll)
                symbols.setdefault(dll,set()).update(names)
        report[name]={k:pe[k] for k in ('machine','subsystem_version','imports','delay_imports')}
    return symbols,report

def import_header(tmp,symbols):
    # Derive from the checked inputs, never from the installation host.
    header=tmp/'host_imports.h'
    rows=[]
    for dll,names in sorted(symbols.items()):
        rows.append('    {L"'+dll+'",\n        '+'\n        '.join('"'+s+'\\0"' for s in sorted(names))+'},')
    header.write_text('static const rx_import rx_required[]={\n'+'\n'.join(rows)+'\n    {NULL,NULL}\n};\n',encoding='ascii')
    return '-DRX_HOST_IMPORTS="'+header.as_posix()+'"'

def build_probe(zig,output,files=None):
    output=Path(output).absolute()
    if output.exists():raise ValueError('Refusing to overwrite existing host check')
    symbols,report=requirements(files or {})
    with tempfile.TemporaryDirectory(prefix='rx-host-') as wd:
        tmp=Path(wd)
        args=compiler(zig,'host_check.c')+[resources(zig,tmp,'HostCheck',False),import_header(tmp,symbols)]
        subprocess.run(args+['-o',str(output)],check=True,timeout=180)
    return dict(exe=str(output),sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                targets=TARGETS,device_access=False,flashable=False,pe=check(output),
                components=report,system_exports=sum(map(len,symbols.values())))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zig',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    print(json.dumps(build_probe(args.zig,args.out),indent=2))
