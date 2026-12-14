"""One public Windows package. Only the interactive Sony route may write."""
import argparse
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'installer'), str(ROOT/'tools')]
from first_install.archive import file_sha
from inspect_distribution_device import plain_directory, plain_stat, SCSI_SHA
from portable_contract import MIB, TARGET, MODEL, canonical, inspect_bundle, need, sha, token
from portable_commit import (complete_bootstrap, installed_source, private_backup,
                             verified_install, wait_player)
from portable_package import (SONY_FILES, UPG, check_tree, plan, prepare_reinstall,
                              read_upstream, sony_copy, write_new)
from portable_player import basic, restored_source, unique
from portable_upgrade import build_upgrade, verify_previous
from portable_windows import (Progress, acknowledge, exclusive, launch, message,
                              private_directory, publish, wait_volume)
from restore_evidence import load_restore
import sony_upg

ADB = ROOT/'runtime/adb/adb.exe'
TOOL = ROOT/'scsitool.exe'
APP = ROOT/'bundle/full.zip'
NO_RECORD = '缺少与当前播放器相符的原厂恢复记录，未执行安装。'
INCOMPLETE = '存在尚未核验完成的安装记录，请保留全部事务并先核对上次结果。'


def check_package():
    for name, digest in SONY_FILES.items():
        need(file_sha(ROOT/name) == digest, 'Sony 更新组件校验失败')
    need(not (ROOT/UPG).exists() and ADB.is_file() and file_sha(TOOL)==SCSI_SHA)
    raw=read_upstream(ROOT/'bundle/nw-zx300.tar.gz')
    need(sony_upg.pack(sony_upg.unpack(raw)) == raw, '本机无法核对引导包')
    return inspect_bundle(APP)


def pick_restore():
    # Windows 7-compatible file dialog. Never change cwd or follow shortcuts.
    class Dialog(c.Structure):
        _fields_ = [('size',w.DWORD),('owner',w.HWND),('instance',w.HINSTANCE),
                    ('filter',w.LPCWSTR),('custom',w.LPWSTR),('custom_size',w.DWORD),
                    ('index',w.DWORD),('file',w.LPWSTR),('length',w.DWORD),
                    ('short',w.LPWSTR),('short_size',w.DWORD),('initial',w.LPCWSTR),
                    ('title',w.LPCWSTR),('flags',w.DWORD),('offset',w.WORD),('ext',w.WORD),
                    ('default',w.LPCWSTR),('data',w.LPARAM),('hook',c.c_void_p),
                    ('template',w.LPCWSTR),('reserved',c.c_void_p),('dw',w.DWORD),('ex',w.DWORD)]
    buf=c.create_unicode_buffer(32768)
    opt=Dialog()
    opt.size=c.sizeof(opt)
    opt.title='选择这台播放器恢复原厂时保存在电脑上的 stock-verification.json'
    opt.filter='Sony 原厂恢复记录\0stock-verification.json\0\0'
    opt.flags=0x0018180C
    opt.file=c.cast(buf,w.LPWSTR)
    opt.length=len(buf)
    need(c.windll.comdlg32.GetOpenFileNameW(c.byref(opt)),NO_RECORD)
    selected=Path(buf.value)
    need(selected.name=='stock-verification.json',NO_RECORD)
    return selected.parent


def ledger(device):
    return Path(os.environ['LOCALAPPDATA'])/'ZX300-Remix'/'portable'/token(device)


def read_entry(path):
    need(plain_stat(path).st_size <= 8*MIB, INCOMPLETE)
    return json.loads(path.read_bytes().decode('utf-8'))


def last_install(home):
    """Require one continuous chain, with no pending or orphaned directories."""
    if not home.exists() and not home.is_symlink():
        return None
    plain_directory(home)
    known={}
    parents=set()
    for folder in home.iterdir():
        plain_directory(folder)
        ident=token(folder.name,16)
        need((folder/'journal.json').is_file(),INCOMPLETE)
        state=read_entry(folder/'journal.json')
        need(state.get('phase')=='verified' and state.get('id')==ident,INCOMPLETE)
        prev=verify_previous(read_entry(folder/'verified.json'))
        need(prev['profile']['id']==ident and prev['profile']['device_sha256']==home.name)
        need(sha(canonical(prev))==state['verified_sha256'])
        for key in ('nonce','manifest','policy','upg'):
            need(prev['prior'][key]==state[key],INCOMPLETE)
        parent=state.get('parent')
        if parent:
            need(token(parent,16) not in parents and parent!=ident,INCOMPLETE)
            parents.add(parent)
        known[ident]=(prev,parent)
    if not known:
        return None
    heads=set(known)-parents
    need(len(heads)==1 and parents <= set(known),INCOMPLETE)
    cursor=heads.pop()
    head=known[cursor][0]
    while cursor:
        need(cursor in known,INCOMPLETE)
        _,cursor=known.pop(cursor)
    need(not known,INCOMPLETE)
    return head


def journal(work, state):
    def persist(phase):
        state.update(phase=phase,updated=int(time.time()))
        data=canonical(state)
        part=work/'journal.part'
        write_new(part,data)
        os.replace(str(part),str(work/'journal.json'))
        with (work/'events.jsonl').open('ab') as f:
            f.write(canonical(dict(phase=phase,time=state['updated'],sha256=sha(data)))+b'\n')
            f.flush()
            os.fsync(f.fileno())
    return persist


def prepare(d,manifest,record,previous,policy,progress):
    ident=secrets.token_hex(8)
    challenge=secrets.token_hex(32)
    need((previous is None)!=(record is None) and policy in ('full','explicit-skip'))
    progress.title='正在核对原厂接口、分区和历史事务…\n请保持 USB 连接，暂时不要播放音乐。'
    if record:
        facts=restored_source(d,record,ident)
        profile=record['profile']
        prior=profile['release']['prior']
        budget=plan(manifest,facts['allocation'],policy)
        progress.title='正在本机生成本次重装数据并回读校验…'
        image,proof=prepare_reinstall(ROOT,record,ident,challenge,policy)
        proof_hash=sha(canonical(proof))
    else:
        facts=installed_source(d,previous)
        progress.title='正在核验原安装清单和目标版本…\n生成增量包需要几分钟，请保持 USB 连接。'
        profile=previous['profile']
        prior=previous['prior']
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'upgrade'
            info=build_upgrade(previous,APP,folder,ident,facts['history_sha256'],TARGET)
            if info is None:
                return {'same':True,'facts':facts}
            image=(folder/'NW_WM_FW.UPG').read_bytes()
            need(sha(image)==info['upg_sha256'])
            proof=json.loads((folder/'manifest.json').read_bytes())
            proof_hash=token(info['manifest_sha256'])
            need(proof_hash==sha(canonical(proof)))
            budget=dict(required=info['space_full_bytes' if policy=='full' else 'space_skip_bytes'])
    need(facts['transactions']<64,'本机事务数量已达支持上限。请保留历史记录，本次未写入。')
    need(d.serial_digest==profile['device_sha256'])
    fresh=basic(d)
    need(fresh['boot']==facts['boot'] and fresh['allocation']==facts['allocation'])
    facts.update(fresh)
    state=dict(id=ident,nonce=challenge,upg=sha(image),manifest=proof_hash,policy=policy,
               boot=facts['boot'],application=budget.get('application',0),target=TARGET,
               parent=prior['id'] if previous else None,source=facts['source'])
    if previous:
        state['application_boot_sha']=profile['normal']['/emmc@bootimg']
    return dict(same=False, facts=facts, budget=budget, state=state, profile=profile,
                image=image, proof=proof, record=record, prior=prior)


def summary(item):
    f=item['facts']
    report=dict(version=TARGET,model=f['model'],source=f['source'],battery=f['battery'],
                allocation=f['allocation'],transactions=f['transactions'],free=f['free'],
                interfaces=f.get('interfaces'),same_version=item['same'],flash_started=False,
                can_install=False)
    if not item['same']:
        b=item['budget']
        missing=max(0,b['required']-f['free'])
        report.update(b,shortfall=missing,can_install=not missing,
                      system_backup=item['state']['policy'],image_bytes=len(item['image']))
    return report


def space_text(report):
    cost=lambda n:(n+MIB-1)//MIB
    body='内部存储可用 %d MiB，本次至少需要 %d MiB。'%(report['free']//MIB,cost(report['required']))
    if 'bootstrap' in report:
        body+='\n应用及暂存 %d MiB，引导 %d MiB，启动备份 %d MiB，系统备份 %d MiB。'%tuple(
            cost(report[k]) for k in ('application','bootstrap','boot_copies','system'))
    if report['shortfall']:
        body+='\n还需腾出至少 %d MiB。请保留全部安装记录和备份。尚未写入播放器。'%cost(report['shortfall'])
    return body


def install(item,home,manifest,progress):
    report=summary(item)
    if report['same_version']:
        message('已核验本机安装的 Remix '+TARGET+'，无需重复更新。')
        return 0
    need(report['can_install'],space_text(report))
    need(c.windll.shell32.IsUserAnAdmin(),'请通过安装 EXE 确认 Windows 管理员提示。')
    profile=item['profile']
    device=profile['device_sha256']
    usb=profile['usb_serial_sha256']
    state=item['state']
    ident=state['id']
    record=item['record']
    need(home==ledger(device))
    need(shutil.disk_usage(Path(os.environ['LOCALAPPDATA'])).free>len(item['image'])+512*MIB,
         '电脑本地暂存空间不足')
    progress.show=False
    route='原厂恢复后重装' if record else '升级'
    if message('NW-ZX300A · Sony 2.02 · Remix '+TARGET+' '+route+'\n'+space_text(report)+
               '\n\n将启动 Sony 更新窗口。请全程保持 USB 连接，等待重启及回执核验完成。继续吗？',0x124)!=6:
        return 0
    progress.show=True
    progress.title='正在核对本机备份和播放器当前状态…'
    d=unique(ADB)
    need(d.serial_digest==device and basic(d)['boot']==state['boot'])
    home.mkdir(parents=True,exist_ok=True)
    for folder in (home,home.parent,home.parent.parent):
        plain_directory(folder)
    prior_install=last_install(home)
    if record:
        need(prior_install is None,INCOMPLETE)
    else:
        need(prior_install and prior_install['profile']==profile and
             prior_install['prior']==item['prior'] and profile['id']==state['parent'],INCOMPLETE)
    work=home/ident
    private_directory(work)
    persist=journal(work,state)
    persist('preparing')
    write_new(work/'proof.json',canonical(item['proof']))
    need(file_sha(work/'proof.json')==state['manifest'])
    if record:
        private_backup(d,work)
    sony=work/'Sony'
    hashes=sony_copy(ROOT,sony,item['image'],state['upg'])
    check_tree(sony,hashes)
    write_new(work/'sony-files.json',canonical(hashes))
    request=('RX1\n{id}\n{nonce}\n{policy}\n{usb}\n{upg}\n'.format(usb=usb,**state)).encode('ascii')
    result=('RXR1\n{id}\n{nonce}\nverified\n{manifest}\n'.format(**state)).encode('ascii')
    write_new(work/'request.txt',request)
    write_new(work/'expected.txt',result)
    live=basic(d)
    need(live['boot']==state['boot'] and live['free']>=report['required'])
    persist('prepared')
    progress.title='请在播放器上开启 USB 大容量存储\n识别内部存储后将打开 Sony 更新窗口。'
    selection=wait_volume(TOOL,usb,timeout=300)
    progress.title='正在核对 WALKMAN 内部存储，准备本次更新…'
    persist('staging')
    publish(TOOL,usb,selection,item['prior'],state['upg'],ident,state['nonce'],
            item['image'],request,record,report['required'])
    persist('staged')
    progress.show=False
    launch(sony,hashes,persist)
    progress.show=True
    if record:
        progress.title='正在等待引导重启完成…\n回到主界面后如已开启 USB 存储共享，请关闭共享。'
        d=wait_player(ADB,device,state['boot'],'/contents/ZX300-FIRST-'+ident+'/stage2-committed')
        progress.title='正在核验启动文件、部署应用并备份原件…\n请勿播放、拔线或操作播放器。'
        complete_bootstrap(d,work,record,state,request,APP,manifest,persist)
    return finish(progress,work,state,profile,request,result,manifest,persist)


def finish(progress,work,state,profile,request,result,manifest,persist,*,quiet=False):
    device,usb=profile['device_sha256'],profile['usb_serial_sha256']
    ident=state['id']
    progress.title='正在等待本次启动的安装回执…\n请保持连接，等待自动导出 USB 存储。'
    upgrade=state['source']=='installed'
    if quiet:
        print('Waiting for RXR1',flush=True)
    acknowledge(TOOL,usb,ident,request,result,upgrade_sha=state['upg'] if upgrade else None)
    persist('acknowledged')
    if quiet:
        print('RXR1 acknowledged; disable USB storage now',flush=True)
    progress.title='请关闭 USB 存储共享，保留 USB 连接\n正在确认安装文件和服务状态…'
    d=wait_player(ADB,device,state.get('application_boot',state['boot']),
                  '/contents/RX'+ident+'/host-confirmed.txt')
    confirmed=verified_install(d,state,profile,manifest)
    write_new(work/'verified.json',canonical(confirmed))
    state['verified_sha256']=sha(canonical(confirmed))
    persist('verified')
    progress.show=False
    if quiet:
        print('Verified portable installation '+TARGET,flush=True)
    else:
        message('Remix '+TARGET+' 安装完成，回执和应用文件已核验。\n本机记录保存在\n'+str(work))
    return 0


def resume_application(d,home,manifest,folder,ident,progress,*,check_only):
    """Exact post-Sony boundary only. No Sony launch, UPG write or new identity."""
    need(c.windll.shell32.IsUserAnAdmin() and folder and home==ledger(d.serial_digest))
    work=home/token(ident,16)
    for path in (home.parent.parent,home.parent,home,work,work/'Sony',work/'sony-before'):
        plain_directory(path)
    need(list(home.iterdir())==[work],INCOMPLETE)
    state=read_entry(work/'journal.json')
    need(state['id']==ident and state['target']==TARGET and state['source']=='restored-stock'
         and state['phase']=='awaiting-device' and state['parent'] is None,INCOMPLETE)
    expected={'journal.json','events.jsonl','stock-boot.img','Sony','sony-before','sony-files.json',
              'request.txt','expected.txt','proof.json'}
    need({p.name for p in work.iterdir()}==expected,INCOMPLETE)
    for path in work.iterdir():
        plain_stat(path)
    events=[json.loads(row) for row in (work/'events.jsonl').read_bytes().splitlines()]
    need([e['phase'] for e in events]==['preparing','prepared','staging','staged',
                                        'sony-intent','awaiting-device'],INCOMPLETE)
    need(events[-1]['sha256']==sha(canonical(state)))
    print('Checking restore evidence and local originals',flush=True)
    record=load_restore(folder)
    p=record['profile']
    need(p['device_sha256']==d.serial_digest)
    need(state['application']==plan(manifest,basic(d)['allocation'],state['policy'])['application'])
    image,proof=prepare_reinstall(ROOT,record,ident,state['nonce'],state['policy'])
    need(proof==read_entry(work/'proof.json') and sha(canonical(proof))==state['manifest'])
    need(sha(image)==state['upg']==file_sha(work/'Sony'/UPG))
    hashes=read_entry(work/'sony-files.json')
    # Sony may log after exit. It is never launched on this branch.
    for key,digest in {**SONY_FILES,UPG:state['upg']}.items():
        need(hashes[key]==digest==file_sha(work/'Sony'/key))
    from portable_contract import APP as CONFIG, STOCK
    originals=work/'sony-before'
    mapping=read_entry(originals/'checks.json')
    need(set(mapping)=={CONFIG,'/system/vendor/sony/plugins/platforms/libqeglfs.so',
                        '/system/vendor/sony/lib/libTunerPlayerService.so',
                        '/system/vendor/sony/lib/libAudioAnalyzerService.so'})
    for name,digest in mapping.items():
        path=originals/name.rsplit('/',1)[1]
        plain_stat(path)
        need(file_sha(path)==token(digest) and (name not in STOCK or digest==STOCK[name]))
    request=('RX1\n{id}\n{nonce}\n{policy}\n{usb}\n{upg}\n'.format(usb=p['usb_serial_sha256'],**state)).encode()
    result=('RXR1\n{id}\n{nonce}\nverified\n{manifest}\n'.format(**state)).encode()
    need((work/'request.txt').read_bytes()==request and (work/'expected.txt').read_bytes()==result)
    print('Checking committed bootstrap, previous receipts and boot-only RX',flush=True)
    persist=journal(work,state)
    def report(phase):
        persist(phase)
        print(phase,flush=True)
    complete_bootstrap(d,work,record,state,request,APP,manifest,report,
                       resume=True,check_only=check_only)
    if check_only:
        print('Application continuation verified; no device writes',flush=True)
        return 0
    return finish(progress,work,state,p,request,result,manifest,report,quiet=True)


def run(args,progress):
    manifest=check_package()
    if args.check_package:
        print(json.dumps(dict(package=True,target=TARGET,files=len(manifest['files']),
                              sony_components=len(SONY_FILES),device_access=False)))
        return 0
    if args.interactive:
        need(c.windll.shell32.IsUserAnAdmin(),'请先确认 Windows 管理员提示。')
    progress.title='正在识别播放器…\n请保持 USB 调试连接，先关闭 USB 存储共享。'
    d=unique(ADB)
    home=ledger(d.serial_digest)
    if args.resume_application or args.check_continuation:
        return resume_application(d,home,manifest,args.restore,
            args.resume_application or args.check_continuation,progress,
            check_only=bool(args.check_continuation))
    previous=last_install(home)
    record=None
    if not previous:
        folder=args.restore
        if not folder and args.interactive:
            progress.show=False
            # A launch-time hint can locate the owner's local archive. It can
            # never select a device, skip a backup or approve an update.
            hint=os.environ.get('ZX300_RESTORE_DIRECTORY')
            folder=Path(hint) if hint and Path(hint).is_absolute() else pick_restore()
            progress.show=True
        need(folder,NO_RECORD)
        progress.title='正在核对本机原厂恢复记录和文件备份…'
        record=load_restore(folder)
        need(d.serial_digest==record['profile']['device_sha256'],NO_RECORD)
    else:
        need(not args.restore,'已找到此播放器的安装记录，请先按升级路线核对。')
    policy='explicit-skip' if args.skip_system_backup else 'full'
    if args.interactive:
        progress.show=False
        choice=message('默认额外备份 800 MiB 系统分区。\n\n是　保留完整系统备份（推荐）\n'
                       '否　明确跳过系统分区备份\n取消　退出\n\n启动分区、被替换文件和历史记录仍会保留。',0x23)
        if choice not in (6,7):
            return 0
        policy='full' if choice==6 else 'explicit-skip'
        progress.show=True
    item=prepare(d,manifest,record,previous,policy,progress)
    if args.preflight:
        report=summary(item)
        print(json.dumps(report,sort_keys=True))
        return 0 if report['can_install'] or report['same_version'] else 3
    return install(item,home,manifest,progress)


def main():
    ap=argparse.ArgumentParser()
    group=ap.add_mutually_exclusive_group(required=True)
    for mode in ('interactive','check-package','preflight'):
        group.add_argument('--'+mode,action='store_true')
    group.add_argument('--resume-application',metavar='EXISTING_RX')
    group.add_argument('--check-continuation',metavar='EXISTING_RX')
    ap.add_argument('--restore',type=Path)
    ap.add_argument('--skip-system-backup',action='store_true')
    args=ap.parse_args()
    if (args.restore and not (args.preflight or args.resume_application or args.check_continuation)
            or args.skip_system_backup and not args.preflight):
        ap.error('Only available for read-only preflight')
    try:
        with exclusive():
            if args.interactive:
                with Progress() as progress:
                    return run(args,progress)
            return run(args,Progress())
    except Exception as exc:
        if not args.interactive:
            raise
        detail=str(exc) if isinstance(exc,ValueError) and any('\u4e00'<=ch<='\u9fff' for ch in str(exc)) else {
            'Local restore evidence could not be verified':'恢复记录或本机原始备份不完整，无法核验。',
            'RX evidence mismatch':'之前的安装回执与备份记录不一致。'
        }.get(str(exc),'校验或连接未完成，请检查设备、USB 模式及本机备份。')
        message(detail+'\n\n如 Sony 更新已开始，请保持连接，不要重新刷写。',0x10)
        return 2


if __name__=='__main__':
    sys.exit(main())
