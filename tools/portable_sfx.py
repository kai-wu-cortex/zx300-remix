"""Build the unsigned, unbound Sony-window SFX from a reviewed local asset tree.

No device operations, historical installer execution or updater launch. Component
hashes protect the extracted runtime. The included coordinator is responsible
for validating model, previous transactions and target payload at install time.
"""
import argparse
import configparser
import io
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_pe import check
from package_native_windows import SCSI_SHA
from package_sony_windows import LANGUAGES, MEMBERS, PINNED, RUNTIME, inventory, run, sha
from sony_exe_shell import parse, reference, repack
from windows_compat import compiler, import_header, requirements, resources

DISPLAY_VERSION = '1.3'
PRODUCT = 'Remix '+DISPLAY_VERSION
ENTRY = 'RemixStart.exe'
UPG = 'Data/Device/NW_WM_FW.UPG'
REQUIRED = {'runtime/python/python.exe', 'installer/portable_host.py',
            'bundle/full.zip', 'bundle/nw-zx300.tar.gz'}
NOTICE = (
    f'{PRODUCT} 社区测试版，未经 Sony 签名或发布。\r\n'
    '适配 Sony 2.02：NW-ZX300A（16 GB）与 NW-ZX300（64 GB）。64 GB 路线尚待实机验证。仅供个人非商业用途。\r\n'
    '原厂首装仍待实机验证，无需旧档案或 SD 卡。原厂新机请选择内置存储并开启 USB 大容量存储。\r\n'
    '已装 Remix 请先关闭共享。助手会识别升级或同版本重装，请保留这台播放器的完整记录。\r\n'
    '请先备份个人文件。按助手提示切换共享，保持 USB 连接，直到助手完成备份和安装结果核验。\r\n\r\n'
    'Community test build. Unsigned and not released by Sony.\r\n'
    'Sony 2.02: NW-ZX300A (16 GB) and NW-ZX300 (64 GB). The 64 GB route awaits device validation. Personal non-commercial use only.\r\n'
    'First installation on stock firmware is pending hardware testing. Enable USB mass storage '
    'for internal storage before starting the assistant. No prior records or SD card required.\r\n'
    'For a reinstall or upgrade, start with USB storage off and retain all records for this player. Back up personal files first.\r\n'
    'Change storage mode only when prompted. Keep USB connected until the assistant '
    'verifies the backups and installation.\r\n\r\n'
)


def _safe_entry(path):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or
            getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError('Links and reparse points are not allowed in installer inputs')
    return info


def _asset_hashes(root):
    if not stat.S_ISDIR(_safe_entry(root).st_mode):
        raise ValueError('Expected a local asset directory')
    pending = [root]
    files = {}
    names = set()
    while pending:
        for path in pending.pop().iterdir():
            info = _safe_entry(path)
            rel = path.relative_to(root)
            key = rel.as_posix()
            if (rel.parts[0] not in {'bundle', 'installer', 'runtime', 'tools'}
                    or not re.fullmatch(r'[A-Za-z0-9_+-][A-Za-z0-9_+.-]*', path.name)
                    or path.name.endswith('.') or path.is_reserved() or len(key) > 150
                    or key.lower() in names or path.name.lower() in {
                        '__pycache__', 'profile.json', 'journal.json', 'receipt.json',
                        'history.txt', 'host.lock', 'backup', 'backups', 'originals'}
                    or path.suffix.lower() in {'.upg', '.p8', '.key', '.log', '.pyc', '.img'}):
                raise ValueError('Unexpected or non-public asset path: '+key)
            names.add(key.lower())
            if len(names) > 255:
                raise ValueError('Asset tree exceeds Windows path protection capacity')
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
            elif stat.S_ISREG(info.st_mode):
                files[key] = sha(path)
            else:
                raise ValueError('Non-regular installer input')
    if not REQUIRED <= files.keys():
        raise ValueError('Missing installer asset: '+', '.join(sorted(REQUIRED-files.keys())))
    return files


def _settings(original, size):
    settings = configparser.ConfigParser(interpolation=None)
    settings.optionxform = str
    settings.read_string(original.decode('utf-16'))
    settings['Package'].update(ProductName='ZX300 '+PRODUCT,
        WindowTitle='ZX300 '+PRODUCT+' 社区测试版 · 首装、重装与升级', TotalFileSize=str(size))
    for section in ('Execution_x86', 'Execution_x64'):
        if settings[section]['FileName'] != 'SoftwareUpdateTool.exe':
            raise ValueError('Unexpected Sony startup program')
        settings[section].update(FileName=ENTRY, ForceElevation='True')
    text = io.StringIO()
    settings.write(text, space_around_delimiters=False)
    return text.getvalue().replace('\n','\r\n').encode('utf-16')


def _configure_sony(root):
    xml = root/'Data/Device/SWUpdate.xml'
    original = xml.read_bytes()
    product = b'<Product>NW-ZX300Series</Product>'
    if original.count(product) != 1:
        raise ValueError('Unexpected Sony product')
    # The initial ROM backup and the extra boot may outlast the stock
    # response window. Do not touch the vendor binaries or the model list.
    timeout=b'<TimeOut>5:00</TimeOut>'
    timer=b'<Timer>10:00</Timer>'
    if original.count(timeout)!=1 or original.count(timer)!=1:
        raise ValueError('Unexpected Sony response window')
    xml.write_bytes(original.replace(product, ('<Product>'+PRODUCT+'</Product>').encode('ascii'))
                    .replace(timeout,b'<TimeOut>15:00</TimeOut>')
                    .replace(timer,b'<Timer>20:00</Timer>'))
    doc = ET.parse(xml)
    devices = [d.findtext('DevicePropertyProductInfo') for d in doc.findall('Devices/Device')]
    if (doc.findtext('Common/Version')!='2.02' or len(devices)!=8
            or set(devices)!={'NW-ZX300', 'NW-ZX300A'}):
        raise ValueError('Unexpected Sony model or firmware rules')
    for lang in LANGUAGES:
        path = root/('Data/Device/disclaimer_'+lang+'.txt')
        old = path.read_bytes()
        path.write_bytes((NOTICE + old.decode('utf-16')).encode('utf-16'))


def _compile(zig, temp, hashes, exports):
    parents = {p for name in hashes for p in Path(name).parents}
    if len(hashes)+len(parents) > 256:
        raise ValueError('File inventory exceeds Windows path protection capacity')
    table = ',\\\n'.join('{L'+json.dumps(n.replace('/', '\\'))+',"'+digest+'"}'
                           for n,digest in sorted(hashes.items()))
    header = temp/'portable_files.h'
    header.write_text('#define RX_SONY_FILES \\\n'+table+'\n', encoding='ascii')
    exe = temp/ENTRY
    args = compiler(zig, 'sony_bridge.c')+['-DRX_PORTABLE',
        '-DRX_PORTABLE_FILES="'+header.as_posix()+'"', import_header(temp, exports)]
    # Sony's SFX elevates interactive launches. The inner host also checks
    # IsUserAnAdmin() before starting the installer. Offline --check-package
    # must be able to verify the extracted tree without requesting elevation.
    args.append(resources(zig,temp,'PortableHost',False))
    subprocess.run(args+['-o',str(exe)],check=True,timeout=180)
    check(exe)
    if 'do_fw_upgrade'.encode('utf-16le') in exe.read_bytes():
        raise ValueError('Direct activation path in host entry')
    return exe


def build(source, zig, scsi, assets, out):
    source,zig,scsi,assets,out = (Path(p).absolute() for p in (source,zig,scsi,assets,out))
    if out.exists() or out.is_symlink():
        raise ValueError('Refusing an existing output directory')
    if not stat.S_ISREG(_safe_entry(source).st_mode):
        raise ValueError('Expected a local Sony reference')
    if not stat.S_ISREG(_safe_entry(scsi).st_mode) or sha(scsi)!=SCSI_SHA:
        raise ValueError('USB helper hash mismatch')
    asset_files = _asset_hashes(assets)
    raw = source.read_bytes()
    original = reference(raw)
    with tempfile.TemporaryDirectory(prefix='rx-portable-') as wd:
        temp = Path(wd)
        sony = temp/'sony'
        sony.mkdir()
        (temp/'sony.cab').write_bytes(original['cab'])
        run('expand.exe',['-F:*','sony.cab','sony'],temp)
        reference_files = inventory(sony)
        if set(reference_files)!=MEMBERS or any(reference_files[n]!=h for n,h in PINNED.items()):
            raise ValueError('Sony reference components changed')
        components = {n:sony/n for n in RUNTIME}
        components.update({'Sony-SFX.exe':source,'scsitool.exe':scsi})
        exports,pe = requirements(components)
        cab = temp/'cab'
        cab.mkdir()
        for name in sorted(MEMBERS-{UPG}):
            dest = cab/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(sony/name,dest)
        _configure_sony(cab)
        for name in asset_files:
            dest = cab/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(assets/name,dest)
        shutil.copyfile(scsi,cab/'scsitool.exe')
        files = inventory(cab)
        if (set(files)!=(MEMBERS-{UPG})|asset_files.keys()|{'scsitool.exe'}
                or files['scsitool.exe']!=SCSI_SHA
                or any(files[n]!=h for n,h in asset_files.items())
                or any(files[n]!=reference_files[n] for n in RUNTIME)):
            raise ValueError('Staged inputs changed')
        launcher = _compile(zig,temp,files,exports)
        shutil.copyfile(launcher,cab/ENTRY)
        files[ENTRY]=sha(launcher)
        ddf=['.OPTION EXPLICIT','.Set Cabinet=ON','.Set Compress=ON','.Set CompressionType=MSZIP',
             '.Set CabinetNameTemplate=remix.cab','.Set DiskDirectoryTemplate=.',
             '.Set MaxDiskSize=0','.Set MaxCabinetSize=0']
        for name in sorted(files):
            windows = name.replace('/','\\')
            ddf.append('"cab\\'+windows+'" "'+windows+'"')
        (temp/'build.ddf').write_text('\n'.join(ddf)+'\n',encoding='ascii')
        run('makecab.exe',['/F','build.ddf'],temp)
        settings = _settings(original['settings'],sum((cab/n).stat().st_size for n in files))
        candidate = temp/'candidate.exe'
        candidate.write_bytes(repack(raw,settings,(temp/'remix.cab').read_bytes()))
        digest = sha(candidate)
        recovered = parse(candidate.read_bytes())
        if recovered['settings']!=settings or recovered['certificate_bytes']:
            raise ValueError('Unexpected Sony settings or outer certificate')
        (temp/'recover.cab').write_bytes(recovered['cab'])
        verified = temp/'verified'
        verified.mkdir()
        run('expand.exe',['-F:*','recover.cab','verified'],temp)
        if inventory(verified)!=files:
            raise ValueError('Final EXE inventory or hashes changed')
        components = {n:verified/n for n in RUNTIME}
        components.update({'Sony-SFX.exe':candidate,'scsitool.exe':verified/'scsitool.exe'})
        if requirements(components)!=(exports,pe):
            raise ValueError('Final Sony component requirements changed')
        out.mkdir(parents=True)
        exe = out/('ZX300-Remix-'+DISPLAY_VERSION+'-Sony-Windows.exe')
        with candidate.open('rb') as src, exe.open('xb') as dst:
            shutil.copyfileobj(src,dst)
        if sha(exe)!=digest:
            raise ValueError('Final output copy changed')
        report = dict(schema=1,exe=str(exe),sha256=digest,bytes=exe.stat().st_size,
                      files=files,firmware_version='2.02',original_runtime_unchanged=True,
                      outer_signature='unsigned Remix',entry=ENTRY,package_reread=True,
                      device_access=False,updater_launched=False,release_ready=False)
        (out/'assembly.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('source','zig','scsi','assets','out'):
        parser.add_argument('--'+key,type=Path,required=True)
    data=build(**vars(parser.parse_args()))
    print(json.dumps({k:data[k] for k in ('exe','sha256','bytes')}))
