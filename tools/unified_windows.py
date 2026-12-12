"""Build one private, device-bound Sony SFX. Never activate an updater.

The catalogue is local build input, not a command/config file read from USB.
Only reconstructed stock bootstraps and independently validated native UPGs
are accepted. Each native branch remains independently guarded in recovery.
"""
import argparse
import configparser
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'installer')]
from package_sony_windows import build as shell, inventory, run, sha, RUNTIME, LANGUAGES
from package_native_windows import SCSI_SHA
from sony_exe_shell import reference,parse,repack
from windows_compat import compiler,resources,requirements,import_header
from native_pe import check
from remix_release import transition,version,digest,evidence
import native_recovery
from first_install.archive import inspect
from stock_bootstrap import build as bootstrap,SOURCE_SHA

RUNTIME_HASH='3c76e482b5595d74eb8a00707effc009d1ab56425b0c8279467965f63f09844b'
COMPAT_RUNTIME={
    'python-3.8.10-embed-win32.zip':'760dc79bcb434ee80b1001a30bb6f798287881851bac6d8137867894d40ef1fc',
    'platform-tools_r30.0.5-windows.zip':'549ba2bdc31f335eb8a504f005f77606a479cc216d6b64a3e8b64c780003661f',
}

def compat_runtime(source,dest):
    """Verified Win32 offline runtime, never installed into PATH or the OS."""
    for filename,expected in COMPAT_RUNTIME.items():
        path=Path(source)/filename
        if path.is_symlink() or not path.is_file():raise ValueError('Missing compatibility archive: '+filename)
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('Changed compatibility archive: '+filename)
        python=filename.startswith('python')
        folder=dest/('python' if python else 'adb')
        folder.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members=archive.namelist() if python else ['platform-tools/'+n for n in
                ('adb.exe','AdbWinApi.dll','AdbWinUsbApi.dll','NOTICE.txt','source.properties')]
            for name in members:
                key=Path(name).name
                if python and key!=name:raise ValueError('Unexpected embedded Python path')
                data=archive.read(name)
                if key=='python38._pth':data=b'python38.zip\n.\n../../../installer\n'
                with (folder/key).open('xb') as f:f.write(data)

def token(s,length=64):
    if not isinstance(s,str) or not re.fullmatch('[0-9a-f]{%d}'%length,s):raise ValueError('Invalid binding')
    return s

def tables(routes):
    if not 1<=len(routes)<=8:raise ValueError('Expected 1–8 checked routes')
    ids=set();selectors=set();lists=[];entries=[]
    for i,r in enumerate(routes):
        ident=token(r['id'],16);history=r['history']
        witness=r.get('first','')
        if witness:token(witness,16)
        if ident in ids or ident in history or len(history)>64:raise ValueError('Invalid transaction set')
        ids.add(ident)
        key=tuple(sorted(history)),witness
        if key in selectors:raise ValueError('Ambiguous route')
        selectors.add(key)
        if r['stock']!=bool(not history and not witness):raise ValueError('Missing installed evidence')
        if history:
            values=[]
            for name,row in sorted(history.items()):
                values.append('{L"RX%s","%s","%s"}'%(token(name,16),token(row['request']),token(row['receipt'])))
            lists.append('static const rx_prior history%d[]={%s};'%(i,','.join(values)))
        entries.append('{%d,L"%s",L"%s","%s",%s,%d}'%(r['stock'],ident,
            'ZX300-FIRST-'+witness if witness else '',token(r['bootstrap']) if witness else '',
            'history%d'%i if history else 'NULL',len(history)))
    if any(ident in ids for r in routes for ident in r['history']):raise ValueError('Source and output transactions overlap')
    return '\n'.join(lists+['static const rx_route rx_routes[]={'+','.join(entries)+'};',
                            '#define RX_COUNT %du'%len(routes),''])

def router(zig,scsi,tmp,out,routes,usb,protected,exports,*,fixture=False,skip=False):
    if sha(scsi)!=SCSI_SHA or Path(scsi).is_symlink():raise ValueError('Unrecognized SCSI helper')
    if out.exists():raise ValueError('Existing router')
    table=tmp/'route_table.h';table.write_text(tables(routes),encoding='ascii')
    cfg=tmp/'router.h'
    if any(not re.fullmatch(r'[A-Za-z0-9_./+-]+',n) or '..' in n for n in protected):raise ValueError('Unexpected member name')
    parents={str(p) for n in protected for p in Path(n).parents}
    if not protected or len(protected)+len(parents)>256:raise ValueError('Protection table capacity')
    files=','.join('{L'+json.dumps(n.replace('/','\\'))+','+json.dumps(token(h))+'}' for n,h in sorted(protected.items()))
    defs={'RX_PACKAGE_READY':'0','RX_PACKAGE_ID':json.dumps('unified-'+token(usb)[:16]),
          'RX_PACKAGE_SHA':json.dumps('0'*64),'RX_MANIFEST_SHA':'RX_PACKAGE_SHA',
          'RX_SUPERSEDED_SHA':'""','RX_USB_SHA':json.dumps(usb),'RX_MODEL':'"0x23000004"',
          'RX_NEED_SKIP':'0ULL','RX_NEED_FULL':'0ULL','RX_SONY_FILES':files,
          'RX_COMMITTED_HASH':json.dumps(digest('committed\n'))}
    defs['RX_STOCK_POLICY']='L" --skip-system-backup "' if skip else 'L" "'
    cfg.write_text(''.join('#define '+k+' '+v+'\n' for k,v in defs.items()),encoding='ascii')
    args=compiler(zig,'sony_bridge.c')+['-DRX_UNIFIED','-DRX_ROUTE_TABLE="'+table.as_posix()+'"',
        '-DRX_PACKAGE_HEADER="'+cfg.as_posix()+'"',import_header(tmp,exports)]
    if fixture:args+=['-DRX_ROUTER_FIXTURE','-Wno-unused-function']
    else:args.append(resources(zig,tmp,'Router',True,[(102,scsi)]))
    subprocess.run(args+['-o',str(out)],check=True,timeout=180)
    check(out)
    if 'do_fw_upgrade'.encode('utf-16le') in out.read_bytes():raise ValueError('Unexpected activation path')

def stage_stock(config,device,target,base,scsi,verified,skip):
    ident=token(config['id'],16)
    history=config['retained_history']
    full=Path(config['full'])
    if sha(full)!=token(config['full_sha256']):raise ValueError('Full payload digest changed')
    original=Path(config['original']).read_bytes()
    if not native_recovery.RECOVERY_REQUIRED<=config['recovery'].keys():raise ValueError('Incomplete stock interfaces')
    required=(native_recovery.NORMAL_REQUIRED-{'/emmc@bootimg','/system/xbin/busybox'})|{'/system/vendor/sony/bin/HgrmMediaPlayerApp.appcfg'}
    if not required<=config['stock'].keys():raise ValueError('Incomplete original Sony interfaces')
    raw,userdata,_=bootstrap(original,(ROOT/'installer/bootstrap/run-stock.sh').read_bytes(),
        (ROOT/'installer/bootstrap/enable-adb.sh').read_bytes(),identity=ident,device_sha256=device['device_sha256'],
        recovery=config['recovery'],stock=config['stock'],history=history,system_backup=not skip)
    d=base/ident;shutil.copytree(verified,d)
    xml=d/'Data/Device/SWUpdate.xml';doc=ET.parse(xml);devices=doc.find('Devices')
    for item in list(devices):
        if item.findtext('DevicePropertyProductInfo')!='NW-ZX300A':devices.remove(item)
    if not len(devices):raise ValueError('No matching stock device')
    doc.find('Package/Product').text='Remix '+target+' - ZX300A first install'
    doc.write(xml,encoding='utf-8',xml_declaration=True)
    for language in LANGUAGES:
        f=d/('Data/Device/disclaimer_'+language+'.txt')
        policy='此包已明确选择跳过完整系统区域备份，保留 boot 与替换文件备份。若不同意请取消。' if skip else '备份系统分区、boot 与被替换文件。'
        f.write_text('Remix '+target+' 原厂首次安装实验包，仅限绑定设备。非 Sony 发布。\n'+policy+'\n'
            '更新窗口退出后请保持 USB 连接，内置 ADB 将继续安装与验收。\n'+f.read_text(encoding='utf-16'),encoding='utf-16')
    (d/'REMIX-PREVIEW.txt').unlink()
    (d/'Data/Device/NW_WM_FW.UPG').write_bytes(raw)
    b=d/'bundle';b.mkdir()
    (b/'NW_WM_FW.UPG').write_bytes(raw);(b/'userdata.tar.gz').write_bytes(userdata)
    shutil.copyfile(scsi,b/'scsitool.exe');shutil.copyfile(full,b/'full.zip')
    if sha(b/'full.zip')!=config['full_sha256'] or sha(b/'scsitool.exe')!=SCSI_SHA:raise ValueError('Staging changed')
    files=inspect(b/'full.zip')['files']
    package=dict(schema=1,id=ident,route='stock-first-bootstrap',model_id='0x23000004',
                 bootstrap_source_sha256=SOURCE_SHA,bootstrap_revision='checked-two-stage-v2',
                 retained_history=history,files=inventory(b),remix_version=target,
                 system_backup='explicit-skip' if skip else 'full',**device)
    (b/'package.json').write_text(json.dumps(package,indent=2),encoding='utf-8')
    runtime=Path(config['runtime_root'])
    hashes=json.loads((runtime/'runtime-manifest.json').read_bytes())['files']
    hashes={n:h for n,h in hashes.items() if n.startswith(('runtime/adb/','runtime/python/'))}
    if digest(json.dumps(hashes,sort_keys=True))!=RUNTIME_HASH:raise ValueError('Unknown stock runtime')
    for n,h in hashes.items():
        path=d/n;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(runtime/n,path)
        if sha(path)!=h:raise ValueError('Changed runtime: '+n)
    compat_runtime(config['compat_archives'],d/'runtime/compat')
    names=['setup_walkman_one.py','first_install.py','remix.py','device_text.py','firmware/stock_host.py']
    names+=['first_install/'+p.name for p in (ROOT/'installer/first_install').glob('*.py')]
    for name in names:
        path=d/'installer'/name;path.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/'installer'/name,path)
    return dict(id=ident,stock=True,history={},action='first'),{n:f['sha256'] for n,f in files.items()}

def stage_native(entry,device,target,source,zig,scsi,base,temp,skip):
    package=Path(entry['package'])
    meta=native_recovery.verify_built_package(package)
    raw=(package/'manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=meta['manifest_sha256']:raise ValueError('Package changed')
    m=json.loads(raw);p=m['profile']
    if any(p[k]!=v for k,v in device.items()):raise ValueError('Mixed device bindings')
    r=dict(stock=False,id=p['id'],history={})
    if p.get('release'):
        kind=transition(p)
        if p['release']['to']!=target:raise ValueError('Mixed release targets')
        prev=p['release']['prior']['id'];proof=evidence(p)
        r['history']=dict(entry.get('older',{}))
        if prev in r['history']:raise ValueError('Duplicate predecessor')
        r['history'][prev]=dict(request=digest(proof['request.txt']),receipt=digest(proof['result.txt']))
        r['action']=kind
    else:
        old=version(entry['from'])
        if old>version(target):raise ValueError('Downgrade refused')
        r.update(first=token(entry['first'],16),bootstrap=token(entry['bootstrap']),
                 action='upgrade' if old<version(target) else 'repair')
    report=shell(source,temp/r['id'],package=package,zig=zig,scsi=scsi,skip_system=skip)
    if report['bridge']['sha256']!=sha(temp/r['id']/'verified/RemixBridge.exe'):raise ValueError('Bridge changed')
    if sha(temp/r['id']/'verified/Data/Device/NW_WM_FW.UPG')!=meta['upg_sha256']:raise ValueError('Different validated branch')
    shutil.copytree(temp/r['id']/'verified',base/r['id'])
    return r,{f['path']:f['after'] for f in m['files']}

def build(spec,source,zig,scsi,out,*,skip=False):
    out=Path(out).absolute();source=Path(source).resolve();scsi=Path(scsi).resolve()
    target=spec['target'];version(target)
    device={k:token(spec[k]) for k in ('device_sha256','usb_serial_sha256')}
    if not spec.get('native'):raise ValueError('No validated installed route')
    raw=source.read_bytes();original=reference(raw)
    if out.exists():raise ValueError('Output already exists')
    with tempfile.TemporaryDirectory(prefix='rx-all-') as work:
        temp=Path(work);base=temp/'cab';base.mkdir()
        shell(source,temp/'ref',zig=zig,scsi=scsi);verified=temp/'ref/verified'
        components={name:verified/name for name in RUNTIME}
        components.update({'Sony-SFX.exe':source,'scsitool.exe':scsi})
        exports,_=requirements(components)
        stages=[stage_native(e,device,target,source,zig,scsi,base,temp,skip) for e in spec['native']]
        if spec.get('stock'):stages.append(stage_stock(spec['stock'],device,target,base,scsi,verified,skip))
        routes=[row for row,files in stages]
        if any(files!=stages[0][1] for row,files in stages):raise ValueError('Routes must install identical public files')
        protected=inventory(base)
        router(zig,scsi,temp,base/'RemixRouter.exe',routes,device['usb_serial_sha256'],protected,exports,skip=skip)
        hashes=inventory(base)
        ddf=['.OPTION EXPLICIT','.Set Cabinet=ON','.Set Compress=ON','.Set CompressionType=MSZIP',
             '.Set CabinetNameTemplate=routes.cab','.Set DiskDirectoryTemplate=.',
             '.Set MaxDiskSize=0','.Set MaxCabinetSize=0']
        ddf+=['"'+str(base/name)+'" "'+name.replace('/','\\')+'"' for name in sorted(hashes)]
        (temp/'routes.ddf').write_text('\n'.join(ddf)+'\n',encoding='utf-8')
        run('makecab.exe',['/F',temp/'routes.ddf'],temp)
        cfg=configparser.ConfigParser(interpolation=None);cfg.optionxform=str
        cfg.read_string(original['settings'].decode('utf-16'))
        cfg['Package'].update(ProductName='ZX300 Remix '+target,WindowTitle='Remix '+target+' 安装与升级（测试版）',
                              TotalFileSize=str(sum((base/n).stat().st_size for n in hashes)))
        for section in ('Execution_x86','Execution_x64'):
            if cfg[section]['FileName']!='SoftwareUpdateTool.exe':raise ValueError('Changed Sony startup')
            cfg[section].update(FileName='RemixRouter.exe',ForceElevation='True')
        text=io.StringIO();cfg.write(text,space_around_delimiters=False)
        settings=text.getvalue().replace('\n','\r\n').encode('utf-16')
        built=repack(raw,settings,(temp/'routes.cab').read_bytes())
        decoded=parse(built)
        if decoded['settings']!=settings or decoded['certificate_bytes']:raise ValueError('Inconsistent outer shell')
        (temp/'verify.cab').write_bytes(decoded['cab']);check_dir=temp/'unpacked';check_dir.mkdir()
        run('expand.exe',['-F:*',temp/'verify.cab',check_dir],temp)
        if inventory(check_dir)!=hashes:raise ValueError('Final SFX entry mismatch')
        if spec.get('stock'):
            stock=check_dir/spec['stock']['id']
            # Build-host Python validates the extracted bundle offline. The
            # embedded runtime is checked byte-for-byte, never run by the builder.
            import runpy
            runpy.run_path(str(ROOT/'installer/firmware/stock_host.py'))['load_package'](stock/'bundle')
        out.mkdir()
        exe=out/('ZX300-Remix-'+target+'-BOUND-EXPERIMENTAL.exe')
        with exe.open('xb') as f:f.write(built)
        if sha(exe)!=hashlib.sha256(built).hexdigest():raise ValueError('Final EXE hash mismatch')
        report=dict(target=target,actions=[r['action'] for r in routes],sha256=sha(exe),
                    backup='explicit-skip' if skip else 'full',files=len(stages[0][1]),
                    release_ready=False,device_access=False,stock_hybrid=bool(spec.get('stock')))
        (out/'assembly.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        return report

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('catalogue','sony-exe','zig','scsi','out'):ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--skip-system-backup',action='store_true')
    args=ap.parse_args()
    print(json.dumps(build(json.loads(args.catalogue.read_bytes()),args.sony_exe,args.zig,args.scsi,args.out,
                           skip=args.skip_system_backup),indent=2))
