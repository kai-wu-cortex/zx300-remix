"""Repackage Sony's original EXE shell locally. No USB/device access.

Builds previews without firmware or experimental existing-Remix candidates with
the headless RX1/RXR1 bridge. Neither static checks nor self-tests constitute
real Sony transport/firmware validation. Never label a candidate release-ready.
"""
import argparse
import configparser
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parent))
from sony_exe_shell import reference,parse,repack
from windows_compat import requirements,build_probe,TARGETS

RUNTIME={'SoftwareUpdateTool.exe','Data/App/WmFwUpdater.dll','Data/App/msvcp100.dll','Data/App/msvcr100.dll'}
PINNED={'SoftwareUpdateTool.exe':'d79d6bbb8d6e743ff84c92e26bfe0541b12abef6bac3258910aee18465a5673f',
        'Data/App/WmFwUpdater.dll':'789d5df53f2bc9b8170518aa1bce83c292a35310dda4bda82e7e54e8e401250b'}
LANGUAGES=('de','en','es','fr','it','ja','ko','pt-br','pt-pt','ru','zh-Hans','zh-Hant')
MEMBERS=RUNTIME|{'Data/Device/SWUpdate.xml','Data/Device/NW_WM_FW.UPG'}|{'Data/Device/disclaimer_'+s+'.txt' for s in LANGUAGES}

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def copy_bound_payload(source,target,expected):
    shutil.copyfile(source,target)
    if sha(target)!=expected:raise ValueError('Payload changed after admission; staged hash mismatch')

def check_route(metadata,*,bridge_protocol=None):
    if bridge_protocol!='RX1/RXR1-v1':
        raise ValueError('Official updater requires the checked RX1/RXR1 request/receipt handshake')
    if metadata.get('schema')!=1 or metadata.get('route')!='self-contained-native' or metadata.get('completion')!='RXR1' or metadata.get('stock_first_install') is not False:
        raise ValueError('Unsupported official-shell firmware route')

def previous_defines(metadata,profile):
    """A retained UPG is admissible only through a verified release handoff.

    The legacy superseded field alone is not proof of a completed predecessor.
    RemixDev is the existing host staging namespace, outside HISTORY_NATIVE;
    do not create or modify an RX transaction to make the history check pass.
    """
    if not profile or profile.get('release') is None:return {}
    from remix_release import request_name,evidence,digest,transition
    transition(profile)
    if any(profile.get(k)!=metadata.get(k) for k in ('id','model_id','usb_serial_sha256')):
        raise ValueError('Previous handoff is not bound to this package/device')
    prior=profile['release']['prior']
    if metadata.get('superseded_upg_sha256') not in (None,'',prior['upg']):
        raise ValueError('Conflicting superseded UPG binding')
    proof=evidence(profile)
    result={'RX_REQUEST_FILE':'L'+json.dumps(request_name(profile)),
            'RX_PREVIOUS':'L"RX'+prior['id']+'"',
            'RX_PREVIOUS_ARCHIVE':'L"RemixDev-'+profile['id']+'"',
            'RX_SUPERSEDED_SHA':json.dumps(prior['upg'])}
    for key,item in [('RX_PREV_RESULT','result.txt'),('RX_PREV_REQUEST','request.txt'),
                     ('RX_PREV_STATE','state'),('RX_PREV_POLICY','system-backup-policy')]:
        result[key]=json.dumps(digest(proof[item]))
    return result

def build_bridge(zig,output,metadata,scsi,hashes,*,system_exports,skip_system=False,retry_request_sha=None,profile=None):
    from package_native_windows import SCSI_SHA
    from native_pe import check
    check_route(metadata,bridge_protocol='RX1/RXR1-v1')
    if Path(scsi).is_symlink() or sha(scsi)!=SCSI_SHA:raise ValueError('Unrecognized USB identity helper')
    zig=Path(zig);output=Path(output).absolute()
    if output.exists():raise ValueError('Refusing to overwrite bridge')
    with tempfile.TemporaryDirectory(prefix='rx-sony-bridge-build-') as temp:
        temp=Path(temp);header=temp/'package.h'
        defines={'RX_PACKAGE_READY':'1','RX_PACKAGE_ID':json.dumps(metadata['id']),
                 'RX_PACKAGE_SHA':json.dumps(metadata['upg_sha256']),
                 'RX_MANIFEST_SHA':json.dumps(metadata['manifest_sha256']),
                 'RX_USB_SHA':json.dumps(metadata['usb_serial_sha256']),
                 'RX_SUPERSEDED_SHA':'""','RX_MODEL':json.dumps(metadata['model_id']),
                 'RX_NEED_SKIP':str(metadata['space_skip_bytes'])+'ULL',
                 'RX_NEED_FULL':str(metadata['space_full_bytes'])+'ULL',
                 'RX_SONY_SKIP':'1' if skip_system else '0',
                 'RX_SONY_FILES':','.join('{L'+json.dumps(n.replace('/','\\'))+','+json.dumps(h)+'}' for n,h in sorted(hashes.items()))}
        previous=previous_defines(metadata,profile)
        if previous:
            if retry_request_sha:raise ValueError('A chained release cannot reuse a legacy retry request')
            defines.update(previous)
        if retry_request_sha:
            if not isinstance(retry_request_sha,str) or len(retry_request_sha)!=64 or any(c not in '0123456789abcdef' for c in retry_request_sha):raise ValueError('Invalid retained request SHA256')
            defines['RX_RETRY_BEFORE_TRANSFER']='1'
            defines['RX_RETRY_REQUEST_SHA']=json.dumps(retry_request_sha)
        header.write_text(''.join('#define '+k+' '+v+'\n' for k,v in defines.items()),encoding='ascii')
        from windows_compat import compiler,resources,import_header
        obj=resources(zig,temp,'SonyBridge',True,[(102,scsi)])
        args=compiler(zig,'sony_bridge.c')+['-DRX_PACKAGE_HEADER="'+header.as_posix()+'"',
            import_header(temp,system_exports),obj,'-o',str(output)]
        subprocess.run(args,check=True,timeout=240)
    raw=output.read_bytes()
    if 'do_fw_upgrade'.encode('utf-16le') in raw or '安装 ZX300 Remix'.encode('utf-16le') in raw:
        raise ValueError('Custom activation/UI leaked into bridge')
    return {'sha256':sha(output),'pe':check(output),'backup_mode':'explicit-skip' if skip_system else 'full'}

def run(tool,args,cwd):
    system=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/tool
    result=subprocess.run([str(system),*map(str,args)],cwd=cwd,capture_output=True,timeout=240,creationflags=0x08000000)
    if result.returncode:raise RuntimeError(tool+' failed: '+result.stdout.decode(errors='replace')[-500:]+result.stderr.decode(errors='replace')[-500:])
    return result.stdout

def inventory(root):
    rows={}
    for p in root.rglob('*'):
        if p.is_symlink():raise ValueError('Unexpected archive symlink')
        if p.is_file():rows[p.relative_to(root).as_posix()]=sha(p)
    return rows

def build_preview(source,output):
    return build(source,output)

def build(source,output,*,package=None,zig=None,scsi=None,skip_system=False,retry_request_sha=None):
    source=Path(source);output=Path(output).absolute()
    if source.is_symlink() or not source.is_file():raise ValueError('Expected original Sony reference EXE')
    raw=source.read_bytes();original=reference(raw)
    metadata=None;profile=None
    if package is not None:
        from native_recovery import verify_built_package
        metadata=verify_built_package(package)
        raw_manifest=(Path(package)/'manifest.json').read_bytes()
        if hashlib.sha256(raw_manifest).hexdigest()!=metadata['manifest_sha256']:raise ValueError('Changed routing manifest')
        profile=json.loads(raw_manifest)['profile']
        check_route(metadata,bridge_protocol='RX1/RXR1-v1')
        if not zig or not scsi:raise ValueError('Bridge compiler/USB helper required')
    elif skip_system or retry_request_sha:raise ValueError('Backup skip/retry requires a bound firmware candidate')
    output.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='rx-sony-cab-') as temp:
        temp=Path(temp);extracted=temp/'original';extracted.mkdir()
        cab=temp/'original.cab';cab.write_bytes(original['cab'])
        run('expand.exe',['-F:*',cab,extracted],temp)
        source_hashes=inventory(extracted)
        if set(source_hashes)!=MEMBERS:raise ValueError('Unexpected official CAB inventory')
        if any(source_hashes[p]!=h for p,h in PINNED.items()):raise ValueError('Official runtime hash mismatch')
        # Include the outer SFX, its delayed imports, Sony's private CRT, the
        # updater and the USB identity helper. The probe stays outside the CAB.
        components={name:extracted/name for name in sorted(RUNTIME)}
        components['Sony-SFX.exe']=source
        if scsi is not None:
            from package_native_windows import SCSI_SHA
            if Path(scsi).is_symlink() or sha(scsi)!=SCSI_SHA:raise ValueError('Unrecognized USB identity helper')
            components['scsitool.exe']=Path(scsi)
        exports,component_report=requirements(components)
        probe=build_probe(zig,output/'ZX300-Remix-Windows-Check.exe',components) if zig else None
        bundle=temp/'bundle';bundle.mkdir()
        for name in sorted(MEMBERS-{'Data/Device/NW_WM_FW.UPG'}):
            dest=bundle/name;dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(extracted/name,dest)
        # Keep original versions/device rules. This is not a version bypass.
        xml=bundle/'Data/Device/SWUpdate.xml'
        doc=ET.parse(xml);doc.find('Package/Product').text='Remix ZX300A - EXPERIMENTAL existing install' if metadata else 'Remix ZX300 - SHELL PREVIEW ONLY'
        if metadata:
            # Narrow, never expand the Sony GUI model filter to unvalidated models.
            devices=doc.find('Devices')
            for device in list(devices):
                if device.findtext('DevicePropertyProductInfo')!='NW-ZX300A':devices.remove(device)
        doc.write(xml,encoding='utf-8',xml_declaration=True)
        notice='Remix official-shell preview only. No firmware is included. This is not a Sony release or a flashable installer.\n'
        if metadata:
            notice='实验性 Remix 官方壳升级候选，仅用于清单绑定的已有 Remix ZX300A。不是原厂首次安装包，也不是 Sony 官方发布。\n请先打开播放器 USB 存储再运行。Sony 窗口负责更新；最终结果须以本机校验记录及 RXR1 回执为准。\n'
            notice+='备份策略：'+('明确跳过完整系统分区备份；仍保留实际替换文件及启动分区备份。' if skip_system else '完整系统分区、实际替换文件和启动分区均备份。')+'\n'
            notice+='本机记录：%LOCALAPPDATA%\\ZX300-Remix\\'+metadata['id']+'\\sony-bridge.log。取消或断开后保留事务，不自动重启官方更新窗口。\n'
            if profile.get('release'):
                from remix_release import transition
                release=profile['release']
                action='同版本修复' if transition(profile)=='repair' else '增量升级'
                notice=f"Remix {release['from']} → {release['to']}  ·  {action}\n"+notice
            copy_bound_payload(Path(package)/'NW_WM_FW.UPG',bundle/'Data/Device/NW_WM_FW.UPG',metadata['upg_sha256'])
            for language in LANGUAGES:
                disclaimer=bundle/('Data/Device/disclaimer_'+language+'.txt')
                old=disclaimer.read_text(encoding='utf-16')
                disclaimer.write_text(notice+'\n--- Sony 原版条款 / Original Sony terms ---\n'+old,encoding='utf-16')
        (bundle/('REMIX-CANDIDATE.txt' if metadata else 'REMIX-PREVIEW.txt')).write_text(notice,encoding='utf-8')
        bridge=None
        if metadata:
            bridge=build_bridge(zig,bundle/'RemixBridge.exe',metadata,scsi,inventory(bundle),
                                system_exports=exports,skip_system=skip_system,retry_request_sha=retry_request_sha,profile=profile)
        hashes=inventory(bundle)
        ddf=['.OPTION EXPLICIT','.Set Cabinet=ON','.Set Compress=ON','.Set CompressionType=MSZIP',
             '.Set CabinetNameTemplate=payload.cab','.Set DiskDirectoryTemplate=.',
             '.Set MaxDiskSize=0','.Set MaxCabinetSize=0']
        for name in sorted(hashes):
            ddf.append('"'+str(bundle/name)+'" "'+name.replace('/','\\')+'"')
        (temp/'build.ddf').write_text('\n'.join(ddf)+'\n',encoding='utf-8')
        run('makecab.exe',['/F',temp/'build.ddf'],temp)
        new_cab=(temp/'payload.cab').read_bytes()
        settings=configparser.ConfigParser(interpolation=None);settings.optionxform=str
        settings.read_string(original['settings'].decode('utf-16'))
        settings['Package']['ProductName']='Remix Official Shell Preview'
        settings['Package']['WindowTitle']='ZX300 Remix 界面预览（无固件，不能安装）'
        settings['Package']['TotalFileSize']=str(sum((bundle/n).stat().st_size for n in hashes))
        for section in ('Execution_x86','Execution_x64'):
            if settings[section]['FileName']!='SoftwareUpdateTool.exe':raise ValueError('Unexpected Sony startup program')
            if metadata:
                settings[section]['FileName']='RemixBridge.exe'
                settings[section]['ForceElevation']='True'
        if metadata:
            settings['Package']['ProductName']='Remix Official Shell Candidate'
            settings['Package']['WindowTitle']='ZX300 Remix 升级测试（仅限已绑定设备）'
        text=io.StringIO();settings.write(text,space_around_delimiters=False)
        result=repack(raw,text.getvalue().replace('\n','\r\n').encode('utf-16'),new_cab)
        exe=output/('ZX300-Remix-Official-Shell-EXISTING-ONLY-CANDIDATE.exe' if metadata else 'ZX300-Remix-Official-Shell-PREVIEW-NOT-INSTALLABLE.exe')
        exe.write_bytes(result)
        # Independently expand the bytes recovered from the final EXE.
        recovered=parse(exe.read_bytes())
        final_settings=configparser.ConfigParser(interpolation=None)
        final_settings.optionxform=str
        final_settings.read_string(recovered['settings'].decode('utf-16'))
        recovered_cab=temp/'recovered.cab';recovered_cab.write_bytes(recovered['cab'])
        verified=output/'verified';verified.mkdir()
        run('expand.exe',['-F:*',recovered_cab,verified],temp)
        if inventory(verified)!=hashes:raise ValueError('Final EXE extraction differs from expected bundle')
        components.update({name:verified/name for name in RUNTIME})
        components['Sony-SFX.exe']=exe
        if requirements(components)!=(exports,component_report):raise ValueError('Final Windows import contract changed')
        for section in ('Execution_x86','Execution_x64'):
            if (dict(final_settings[section])!=dict(settings[section]) or
                final_settings[section]['FileName']!=('RemixBridge.exe' if metadata else 'SoftwareUpdateTool.exe') or
                final_settings[section].getboolean('ForceElevation')!=bool(metadata)):
                raise ValueError('Inconsistent Windows startup route')
        if any(hashes[n]!=source_hashes[n] for n in RUNTIME):raise ValueError('Official runtime was altered')
        report=dict(schema=1,exe=str(exe),exe_sha256=sha(exe),flashable=metadata is not None,release_ready=False,
                    official_sfx_reused=True,original_runtime_unchanged=True,
                    certificate_bytes=recovered['certificate_bytes'],outer_signature='unsigned Remix',
                    runtime_sha256={n:hashes[n] for n in sorted(RUNTIME)},
                    firmware_version=doc.findtext('Common/Version'),
                    device_names=sorted({e.text for e in doc.findall('Devices/Device/DevicePropertyProductInfo')}),
                    bridge=bridge,package_id=metadata['id'] if metadata else None,
                    device_access=False,updater_launched=False,windows7_tested=False,
                    windows_targets=TARGETS,windows_verified=[],host_check=probe,components=component_report,
                    system_exports=sum(map(len,exports.values())),
                    blockers=['actual official transport/normal-boot receipt test','stock-first self-contained route',
                              'physical Windows 7 SP1, 8, 8.1, 10 and 11 validation for this build'])
        (output/'shell-verification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sony-exe',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preview',action='store_true',help='No firmware; never flashable')
    mode.add_argument('--candidate',type=Path,help='Verified native package; existing-Remix experiment, NOT release')
    parser.add_argument('--zig',type=Path);parser.add_argument('--scsi',type=Path)
    parser.add_argument('--skip-system-backup',action='store_true',help='Explicitly bind this candidate to skip full system backup')
    parser.add_argument('--retry-request-sha',help='Explicitly resume the unchanged RX1 after verified pre-transfer failure; preserve old intent')
    args=parser.parse_args();print(json.dumps(build(args.sony_exe,args.out,package=args.candidate,zig=args.zig,scsi=args.scsi,skip_system=args.skip_system_backup,retry_request_sha=args.retry_request_sha),indent=2))
