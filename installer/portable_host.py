"""One public Windows package. Only the interactive Sony route may write."""
import argparse
import ctypes as c
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'installer'), str(ROOT/'tools')]
import portable_factory as factory
import portable_windows as windows
from first_install.archive import file_sha
from inspect_distribution_device import ERROR_CODES, plain_directory, plain_stat, SCSI_SHA
from portable_contract import MIB, TARGET, MODEL, canonical, inspect_bundle, need, sha, token, model_info
from portable_commit import (complete_bootstrap, installed_source, private_backup,
                             verified_install, wait_player)
from portable_package import (SONY_FILES, UPG, check_tree, plan, prepare_reinstall,
                              read_upstream, sony_copy, write_new)
from portable_player import DiscoveryError, NoAdb, basic, restored_source, unique
from portable_upgrade import build_upgrade, verify_previous
from portable_windows import (Progress, acknowledge, exclusive, launch, message,
                              private_directory, publish, wait_volume)
from restore_evidence import load_restore
import sony_upg

ADB = ROOT/'runtime/adb/adb.exe'
TOOL = ROOT/'scsitool.exe'
APP = ROOT/'bundle/full.zip'
NO_RECORD = ('本机缺少匹配的安装记录。已装 Remix 请使用上次安装的 Windows 用户，保留播放器上的全部文件。'
             '\n原厂新机请开启内置 USB 存储。')
INCOMPLETE = '存在尚未核验完成的安装记录，请保留全部事务并先核对上次结果。'
STAGES = {
    'startup':'启动安装助手', 'package':'校验安装包', 'usb':'识别 USB 设备',
    'drive':'读取内置盘', 'ledger':'核对电脑安装记录', 'adb':'等待播放器连接',
    'policy':'选择备份', 'history':'核对播放器、历史事务与备份', 'build':'生成并回读更新包',
    'check':'复核播放器状态', 'confirm':'确认安装', 'prepare':'保存本机事务',
    'share':'等待开启存储共享', 'staging':'暂存安装文件', 'sony':'Sony 更新',
    'bootstrap':'核验引导与部署应用', 'receipt':'核验更新回执', 'verify':'核验安装文件',
}
VOLUME_OFFLINE = {'volume-mapping-unavailable','single-physical-target-unverified'}


def failure_message(exc,stage):
    """Do not copy exception repr, command lines, file paths or USB IDs into dialogs."""
    code=type(exc).__name__
    detail='此步骤未通过，请保留原件和安装记录。'
    if isinstance(exc,windows.InspectionError):
        reason=str(exc)
        if reason in VOLUME_OFFLINE or reason=='direct-disk-volume-required':
            detail='Windows 未能确认内置盘。原厂新机请开启内置存储共享，已装 Remix 请关闭共享。'
        elif reason.startswith('usb-'):
            detail='无法通过 USB 核实 WALKMAN，请检查内置存储共享和本机 USB 驱动。'
        else:
            detail='文件或存储检查未通过，请保留原件和安装记录。'
        if reason in ERROR_CODES:
            code=reason
    elif isinstance(exc,subprocess.TimeoutExpired):
        detail='等待播放器响应超时。请检查 USB 连接、播放器和本机 ADB 驱动。'
    elif isinstance(exc,OSError):
        win=getattr(exc,'winerror',None)
        if isinstance(win,int):
            code+=' / WinError '+str(win)
        elif isinstance(exc.errno,int):
            code+=' / '+str(exc.errno)
        if win in (21,1112,1167):
            detail='内置盘未就绪。请保持接线，原厂首装请等待 WALKMAN 内置盘出现，已装 Remix 请关闭共享。'
        elif win in (32,33):
            detail='文件正在被其他程序占用。请先关闭占用安装文件的窗口。'
        elif win==112 or exc.errno==28:
            detail='存储空间不足，请检查电脑和播放器剩余空间。'
        elif isinstance(exc,PermissionError):
            detail='文件访问权限不足。请使用上次安装的 Windows 用户并确认管理员提示。'
        elif isinstance(exc,FileNotFoundError):
            detail='所需的文件或盘符已不可用，请检查 USB 模式和本机文件是否完整。'
        else:
            detail='Windows 未能完成读写，请检查本机临时目录和设备连接。'
    elif isinstance(exc,UnicodeError):
        detail='返回数据的编码不正确，无法核对记录。'
    elif isinstance(exc,ValueError):
        if str(exc)=='Local restore evidence could not be verified':
            detail='恢复记录或本机原始备份不完整，无法核验。'
        elif str(exc)=='RX evidence mismatch':
            detail='之前的安装回执与备份记录不一致。'
        elif (isinstance(exc,DiscoveryError) or type(exc) is ValueError) and any(
                '\u4e00'<=ch<='\u9fff' for ch in str(exc)):
            detail=str(exc)
    # A fixed source location lets the maintainer distinguish failures without a private log.
    tb=exc.__traceback__
    point=''
    while tb:
        frame=tb.tb_frame.f_code
        name=Path(frame.co_filename).stem
        if name in {'portable_host','portable_windows','portable_player','portable_commit',
                    'portable_factory','portable_upgrade','portable_deploy','portable_package',
                    'native_recovery','inspect_distribution_device','restore_evidence'}:
            point=' / '+name.replace('portable_','')+'-'+str(tb.tb_lineno)
        tb=tb.tb_next
    if stage in ('sony','bootstrap','receipt','verify'):
        advice='请保持 USB 连接、保留记录，不要重复刷写。'
    elif stage=='staging':
        advice='Sony 更新尚未启动。请保留暂存文件和事务，不要再次启动安装。'
    elif stage in ('prepare','share'):
        advice='本次尚未启动 Sony 更新。请保留电脑上的事务和备份。'
    else:
        advice='本次未写入播放器，尚未启动 Sony 更新。'
    return STAGES.get(stage,STAGES['startup'])+'未完成\n'+detail+'\n\n'+advice+'\n诊断码 '+code+point


def check_package():
    for name, digest in SONY_FILES.items():
        need(file_sha(ROOT/name) == digest, 'Sony 更新组件校验失败')
    need(not (ROOT/UPG).exists() and ADB.is_file() and file_sha(TOOL)==SCSI_SHA)
    raw=read_upstream(ROOT/'bundle/nw-zx300.tar.gz')
    need(sony_upg.pack(sony_upg.unpack(raw)) == raw, '本机无法核对引导包')
    return inspect_bundle(APP)


def ledger(device):
    value=os.environ.get('LOCALAPPDATA')
    base=Path(value) if value else windows.local_application_data()
    need(base.is_absolute(),'无法定位当前 Windows 用户的本地安装记录。')
    return base/'ZX300-Remix'/'portable'/token(device)


def startup_read(read,*args):
    """Only for preflight reads of local files, never replay a transaction."""
    for delay in (0.2,0.6,None):
        try:
            return read(*args)
        except OSError as exc:
            if delay is None or getattr(exc,'winerror',None) not in (32,33):
                raise
            time.sleep(delay)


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
    need(all(item[0]['profile']['model_id']==head['profile']['model_id'] for item in known.values()),
         '历史事务链中存在不同机型，已保留全部记录。')
    while cursor:
        need(cursor in known,INCOMPLETE)
        _,cursor=known.pop(cursor)
    need(not known,INCOMPLETE)
    return head


def journal(work, state):
    def persist(phase,*,sony_exit=None):
        event=dict(phase=phase)
        if sony_exit is not None:
            need(phase=='awaiting-device' and type(sony_exit) is int and 0<=sony_exit<=0xffffffff)
            event['sony_exit']='0x%08X'%sony_exit
        state.update(phase=phase,updated=int(time.time()))
        data=canonical(state)
        part=work/'journal.part'
        write_new(part,data)
        os.replace(str(part),str(work/'journal.json'))
        with (work/'events.jsonl').open('ab') as f:
            f.write(canonical(dict(event,time=state['updated'],sha256=sha(data)))+b'\n')
            f.flush()
            os.fsync(f.fileno())
    return persist


def prepare(d,manifest,record,previous,policy,progress,*,repair=False):
    progress.stage='history'
    ident=secrets.token_hex(8)
    challenge=secrets.token_hex(32)
    need((previous is None)!=(record is None) and policy in ('full','explicit-skip'))
    need(not repair or (previous and previous['version']==TARGET))
    progress.title='正在核对原厂接口、分区和历史事务…\n请保持 USB 连接，暂时不要播放音乐。'
    if record:
        facts=restored_source(d,record,ident)
        profile=record['profile']
        prior=profile['release']['prior']
        budget=plan(manifest,facts['allocation'],policy)
        progress.stage='build'
        progress.title='正在本机生成本次重装数据并回读校验…'
        image,proof=prepare_reinstall(ROOT,record,ident,challenge,policy)
        proof_hash=sha(canonical(proof))
    else:
        facts=installed_source(d,previous)
        progress.stage='build'
        progress.title='正在生成同版重装包…' if repair else '正在生成升级包…'
        progress.title+='\n请保持 USB 连接，这可能需要几分钟。'
        profile=previous['profile']
        prior=previous['prior']
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'upgrade'
            info=build_upgrade(previous,APP,folder,ident,facts['history_sha256'],TARGET,repair=repair)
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
    progress.stage='check'
    fresh=basic(d)
    need(fresh['boot']==facts['boot'] and fresh['allocation']==facts['allocation']
         and fresh['model']==facts['model']==profile['model_id'])
    facts.update(fresh)
    state=dict(id=ident,nonce=challenge,upg=sha(image),manifest=proof_hash,policy=policy,
               boot=facts['boot'],application=budget.get('application',0),target=TARGET,
               parent=prior['id'] if previous else None,source=facts['source'])
    if previous:
        state['application_boot_sha']=profile['normal']['/emmc@bootimg']
    return dict(same=False, repair=repair, facts=facts, budget=budget, state=state, profile=profile,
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
    if f['source']=='factory':
        report.update(can_install=False,can_stage=not missing,requires_device_verification=True)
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
    first=report['source']=='factory'
    need(report['can_stage'] if first else report['can_install'],space_text(report))
    need(c.windll.shell32.IsUserAnAdmin(),'请通过安装 EXE 确认 Windows 管理员提示。')
    profile=item['profile']
    device=profile['device_sha256']
    usb=profile['usb_serial_sha256']
    state=item['state']
    ident=state['id']
    record=item['record']
    need(home==ledger(device))
    need(shutil.disk_usage(home.parents[2]).free>len(item['image'])+512*MIB,
         '电脑本地暂存空间不足')
    progress.show=False
    route='原厂恢复后重装' if record else '升级'
    if item.get('repair'):
        route='同版本重装\n保留旧事务，复用校验一致的应用文件，重新写入验收文件。'
    if first:
        route=('原厂首次安装（测试版）\n确认当前为原厂 2.02、电量至少 50%、已停止播放且已备份个人文件。'
               '\n重启后需要 Windows ADB 驱动。请退出安卓模拟器，断开其他 USB 调试设备。'
               '\n已识别内置盘。系统、接口和原件将在设备上核验，失败将停止。')
    if message(model_info(profile['model_id'])['name']+' · Sony 2.02 · Remix '+TARGET+' '+route+'\n'+space_text(report)+
               '\n\n将启动 Sony 更新窗口。请全程保持 USB 连接，等待重启及回执核验完成。'
               '\n若 Sony 报 0x80045214，请仅退出已报错的 Sony 窗口，保留此助手等待核验。'
               '\n播放器更新期间不要拔线、重启或重复安装。继续吗？',0x124)!=6:
        return 0
    progress.show=True
    progress.stage='check'
    progress.title='正在核对本机备份和播放器当前状态…'
    if first:
        factory.recheck(TOOL,item['media'],report['required'],pristine=True)
    else:
        d=unique(ADB,progress=progress,expected=device)
        live=basic(d)
        need(d.serial_digest==device and live['boot']==state['boot'] and live['model']==profile['model_id'])
    progress.stage='prepare'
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
    if record and not first:
        private_backup(d,work)
    sony=work/'Sony'
    hashes=sony_copy(ROOT,sony,item['image'],state['upg'],model=profile['model_id'])
    check_tree(sony,hashes)
    write_new(work/'sony-files.json',canonical(hashes))
    request=('RX1\n{id}\n{nonce}\n{policy}\n{usb}\n{upg}\n'.format(usb=usb,**state)).encode('ascii')
    result=('RXR1\n{id}\n{nonce}\nverified\n{manifest}\n'.format(**state)).encode('ascii')
    write_new(work/'request.txt',request)
    write_new(work/'expected.txt',result)
    if first:
        persist('prepared')
        progress.title='正在核对首装目标并暂存到 WALKMAN 内置盘…'
        persist('staging')
        progress.stage='staging'
        factory.stage(TOOL,item['media'],ident,state['nonce'],item['image'],state['upg'],report['required'])
    else:
        live=basic(d)
        need(live['boot']==state['boot'] and live['free']>=report['required']
             and live['model']==profile['model_id'])
        persist('prepared')
        progress.stage='share'
        progress.title='请在播放器上开启 USB 大容量存储\n识别内部存储后将打开 Sony 更新窗口。'
        selection=wait_volume(TOOL,usb,timeout=300,device=device,model=profile['model_id'])
        progress.title='正在核对 WALKMAN 内部存储，准备本次更新…'
        persist('staging')
        progress.stage='staging'
        publish(TOOL,usb,selection,item['prior'],state['upg'],ident,state['nonce'],
                item['image'],request,record,report['required'],device=device,model=profile['model_id'])
    persist('staged')
    progress.show=False
    progress.stage='sony'
    launch(sony,hashes,persist)
    progress.show=True
    if record:
        progress.stage='bootstrap'
        progress.title='正在等待引导重启完成…\n回到主界面后如已开启 USB 存储共享，请关闭共享。'
        d=wait_player(ADB,device,state['boot'],'/contents/ZX300-FIRST-'+ident+'/stage2-committed',first=first,progress=progress)
        progress.title='正在核验启动文件、部署应用并备份原件…\n请勿播放、拔线或操作播放器。'
        complete_bootstrap(d,work,record,state,request,APP,manifest,persist)
    return finish(progress,work,state,profile,request,result,manifest,persist)


def finish(progress,work,state,profile,request,result,manifest,persist,*,quiet=False):
    progress.stage='receipt'
    device,usb=profile['device_sha256'],profile['usb_serial_sha256']
    ident=state['id']
    progress.title='正在等待本次启动的安装回执…\n请保持连接，等待自动导出 USB 存储。'
    upgrade=state['source']=='installed'
    if quiet:
        print('Waiting for RXR1',flush=True)
    acknowledge(TOOL,usb,ident,request,result,upgrade_sha=state['upg'] if upgrade else None,
                device=device if state['source']!='restored-stock' else None,model=profile['model_id'])
    persist('acknowledged')
    progress.stage='verify'
    if quiet:
        print('RXR1 acknowledged; disable USB storage now',flush=True)
    progress.title='已收到回执，请在播放器上关闭 USB 共享\n保持接线，等待内置存储就绪…'
    d=wait_player(ADB,device,state.get('application_boot',state['boot']),
                  '/contents/RX'+ident+'/host-confirmed.txt',progress=progress)
    progress.title='内置存储已就绪，正在核验文件和服务…\n即使播放器显示“正在准备”，也请保持接线。'
    confirmed=verified_install(d,state,profile,manifest)
    write_new(work/'verified.json',canonical(confirmed))
    state['verified_sha256']=sha(canonical(confirmed))
    persist('verified')
    progress.show=False
    if quiet:
        print('Verified portable installation '+TARGET,flush=True)
    else:
        message('Remix '+TARGET+' 安装完成，回执和应用文件已核验。\n'
                '若播放器仍显示“正在准备”，请确认没有传输，断开 USB 后等待。'
                '若仍未恢复，请正常关机再开机，无需再次安装。\n本机记录保存在\n'+str(work))
    return 0


def interrupted_first(home):
    """A routing hint, never permission to write or replay a Sony update."""
    if not home.exists():
        return None
    plain_directory(home)
    dirs=list(home.iterdir())
    if len(dirs)!=1:
        return None
    work=dirs[0]
    plain_directory(work)
    if not (work/'journal.json').is_file():
        return None
    state=read_entry(work/'journal.json')
    if (state.get('source')=='factory' and state.get('phase')=='awaiting-device'
            and state.get('id')==work.name and state.get('target')==TARGET and state.get('parent') is None):
        return token(work.name,16)
    return None


def continue_first(d,home,manifest,ident,progress,*,check_only):
    """Only after both Sony stages, before any application staging. No updater launch."""
    need(c.windll.shell32.IsUserAnAdmin() and home==ledger(d.serial_digest),INCOMPLETE)
    work=home/token(ident,16)
    for path in (home.parent.parent,home.parent,home,work,work/'Sony'):
        plain_directory(path)
    need(interrupted_first(home)==ident,INCOMPLETE)
    expected={'journal.json','events.jsonl','Sony','sony-files.json','request.txt','expected.txt','proof.json'}
    need({p.name for p in work.iterdir()}==expected,INCOMPLETE)
    for path in work.iterdir():
        plain_stat(path)
    state=read_entry(work/'journal.json')
    need(state['id']==ident and state['phase']=='awaiting-device',INCOMPLETE)
    events=[json.loads(row) for row in (work/'events.jsonl').read_bytes().splitlines()]
    need([e['phase'] for e in events]==['preparing','prepared','staging','staged','sony-intent','awaiting-device']
         and events[-1]['sha256']==sha(canonical(state)),INCOMPLETE)
    progress.title='正在只读核对上次首装的引导结果和备份…'
    record=factory.recover(ROOT,d.serial_digest,state,read_entry(work/'proof.json'))
    profile=record['profile']
    amount=factory.budget(manifest,basic(d)['allocation'],state['policy'])
    need(state['application']==amount['application'],INCOMPLETE)
    hashes=read_entry(work/'sony-files.json')
    for name,h in {**SONY_FILES,UPG:state['upg']}.items():
        plain_stat(work/'Sony'/name)
        need(hashes[name]==h==file_sha(work/'Sony'/name),INCOMPLETE)
    request=('RX1\n{id}\n{nonce}\n{policy}\n{usb}\n{upg}\n'.format(usb=profile['usb_serial_sha256'],**state)).encode()
    result=('RXR1\n{id}\n{nonce}\nverified\n{manifest}\n'.format(**state)).encode()
    need((work/'request.txt').read_bytes()==request and (work/'expected.txt').read_bytes()==result,INCOMPLETE)
    persist=journal(work,state)
    complete_bootstrap(d,work,record,dict(state),request,APP,manifest,persist,check_only=True)
    if check_only:
        print('Factory bootstrap and backups verified; no writes')
        return 0
    progress.show=False
    if message('已核验这台播放器上次首装的两阶段引导和原件备份。继续部署应用并正常重启一次吗？'
               '\n将沿用同一事务，不再启动 Sony 更新。',0x124)!=6:
        return 0
    progress.show=True
    progress.title='正在继续上次首装，核对应用和备份…'
    need(read_entry(work/'journal.json')==state and interrupted_first(home)==ident,INCOMPLETE)
    complete_bootstrap(d,work,record,state,request,APP,manifest,persist)
    return finish(progress,work,state,profile,request,result,manifest,persist)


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


def legacy_archive(d):
    hint=os.environ.get('ZX300_RESTORE_DIRECTORY')
    if hint and Path(hint).is_absolute():
        return Path(hint)
    # A hint only; load_restore and restored_source must still verify both ends.
    status=d.shell('if test ! -e /system/vendor/rockbox-zx300 && test -f /data/zx300-remix-first/complete; then\n'
                   ' for directory in /contents/ZX300-RESTORE-*; do\n'
                   '  if test -d "$directory" && test ! -L "$directory"; then echo restored; break; fi\n'
                   ' done\nfi')
    return windows.restore_directory() if status=='restored' else None


def wait_internal(expected,progress,timeout=120,*,initial=None):
    """Wait for the previously identified player, never fall back to first install."""
    progress.stage='adb'
    deadline=time.monotonic()+timeout
    progress.title='检测到安装记录，正在核对播放器…\n若已回到主界面，请关闭 USB 存储共享，保持连接。'
    while time.monotonic()<deadline:
        try:
            d=initial if initial is not None else unique(ADB,expected=expected)
            initial=None
        except NoAdb:
            time.sleep(1)
            continue
        if d.serial_digest!=expected:
            raise DiscoveryError('播放器身份已变化，请保持同一台播放器连接。')
        try:
            status=d.shell('if test -z "$($B cat /sys/class/android_usb/android0/f_mass_storage/lun*/file)" '
                           '&& $B grep -Eq "^/emmc@contents /contents vfat rw," /proc/mounts; '
                           'then echo ready; else echo shared; fi',timeout=10)
        except subprocess.TimeoutExpired:
            # Only the mount-status read may be repeated, always re-bind USB first.
            time.sleep(1)
            continue
        if status=='ready':
            return d
        if status!='shared':
            raise DiscoveryError('无法确认播放器的存储状态，请检查 USB 连接。')
        time.sleep(1)
    raise DiscoveryError('等待播放器超时。请在正常主界面关闭 USB 存储共享，检查 Windows ADB 驱动。')


def discover(args,progress):
    """Return one validated transport. A retained drive letter cannot force factory mode."""
    progress.stage='usb'
    if getattr(args,'first_install',False):
        return None,windows.first_volume(TOOL,pristine=False)
    expected=windows.mounted_device() if args.interactive else None
    if not expected:
        try:
            return unique(ADB,progress=progress),None
        except NoAdb:
            expected=windows.mounted_device() if args.interactive else None
            if not expected:
                raise
    progress.stage='ledger'
    home=ledger(expected)
    # A known player can have a stale, inaccessible disk object on Windows.
    # Read the PC chain before opening that filesystem or issuing SCSI queries.
    if startup_read(interrupted_first,home) or startup_read(last_install,home):
        return wait_internal(expected,progress),None
    progress.stage='drive'
    try:
        media=windows.first_volume(TOOL,pristine=False)
    except (windows.InspectionError,OSError) as exc:
        # Windows may keep the LUN and drive letter while the volume is offline.
        # An unavailable mapping can select a read-only ADB check, never grant
        # permission to install or make a player count as clean factory stock.
        if str(exc) not in VOLUME_OFFLINE and getattr(exc,'winerror',None) not in (21,1112,1167):
            raise
        try:
            d=unique(ADB,expected=expected)
        except NoAdb:
            raise exc from None
        return wait_internal(expected,progress,initial=d),None
    if media['device_sha256']!=expected:
        raise DiscoveryError('播放器身份已变化，请保持同一台播放器连接。')
    try:
        history=windows.storage_history(media['selection'][1])
    except ValueError as exc:
        raise DiscoveryError(str(exc)) from exc
    if history:
        return wait_internal(expected,progress),None
    return None,media


def run(args,progress):
    progress.stage='package'
    manifest=startup_read(check_package)
    if args.check_package:
        print(json.dumps(dict(package=True,target=TARGET,files=len(manifest['files']),
                              sony_components=len(SONY_FILES),device_access=False)))
        return 0
    if args.interactive:
        need(c.windll.shell32.IsUserAnAdmin(),'请先确认 Windows 管理员提示。')
    continuation=args.resume_application or args.check_continuation
    progress.title='正在识别播放器…\n原厂新机请开启内置 USB 存储，已装 Remix 请关闭共享。'
    record=previous=None
    d,media=discover(args,progress)
    progress.stage='ledger'
    if media is not None:
        home=ledger(media['device_sha256'])
        need(not interrupted_first(home),'检测到待核验的首装。更新中请保持连接，回到主界面后请关闭共享，通过 ADB 核验。')
        need(last_install(home) is None,'此机已有安装记录，请关闭共享并使用升级路线。')
        progress.stage='drive'
        factory.recheck(TOOL,media,0,pristine=True)
        factory.check_root(media['selection'][1])
    else:
        home=ledger(d.serial_digest)
        pending=startup_read(interrupted_first,home)
        if pending:
            progress.stage='bootstrap'
            need(not args.restore and not args.skip_system_backup and (not continuation or continuation==pending),
                 INCOMPLETE)
            return continue_first(d,home,manifest,pending,progress,check_only=not args.interactive)
        if continuation:
            return resume_application(d,home,manifest,args.restore,continuation,progress,
                                      check_only=bool(args.check_continuation))
        previous=startup_read(last_install,home)
        if not previous:
            # Restored devices can still use their original trusted local archive.
            # Factory installations never enter this branch or request a file.
            folder=args.restore
            if not folder and args.interactive:
                progress.show=False
                folder=legacy_archive(d)
                progress.show=True
            need(folder,NO_RECORD)
            progress.title='正在核对本机原厂恢复记录和文件备份…'
            record=load_restore(folder)
            need(d.serial_digest==record['profile']['device_sha256'],NO_RECORD)
        else:
            need(not args.restore,'已找到此播放器的安装记录，请先按升级路线核对。')
    policy='explicit-skip' if args.skip_system_backup else 'full'
    repair=False
    if args.interactive:
        progress.stage='policy'
        progress.show=False
        repair=bool(previous and previous['version']==TARGET)
        if repair:
            action='本机记录已是 Remix '+TARGET+'。继续将核验同版本重装，保留音乐及旧事务。'
        elif previous:
            action='已识别 Remix '+previous['version']+'，准备升级到 '+TARGET+'。'
        else:
            action='准备原厂首次安装。' if media else '准备原厂恢复后重装。'
        choice=message(action+'\n默认额外备份 800 MiB 系统分区。\n\n是　保留完整系统备份（推荐）\n'
                       '否　明确跳过系统分区备份\n取消　退出\n\n启动分区、被替换文件和历史记录仍会保留。',0x23)
        if choice not in (6,7):
            return 0
        policy='full' if choice==6 else 'explicit-skip'
        progress.show=True
    if media is not None:
        progress.stage='build'
        progress.title='正在本机核验首装组件和存储空间…'
        item=factory.prepare(ROOT,manifest,media,policy)
    else:
        item=prepare(d,manifest,record,previous,policy,progress,repair=repair)
    if args.preflight:
        report=summary(item)
        print(json.dumps(report,sort_keys=True))
        return 0 if report['can_install'] or report['same_version'] or report.get('can_stage') else 3
    progress.stage='confirm'
    return install(item,home,manifest,progress)


def main():
    ap=argparse.ArgumentParser()
    group=ap.add_mutually_exclusive_group(required=True)
    for mode in ('interactive','check-package','preflight'):
        group.add_argument('--'+mode,action='store_true')
    group.add_argument('--resume-application',metavar='EXISTING_RX')
    group.add_argument('--check-continuation',metavar='EXISTING_RX')
    ap.add_argument('--restore',type=Path)
    ap.add_argument('--first-install',action='store_true',help='Read-only stock USB preflight only')
    ap.add_argument('--skip-system-backup',action='store_true')
    args=ap.parse_args()
    if args.first_install and (not args.preflight or args.restore or args.resume_application or args.check_continuation):
        ap.error('--first-install is a separate read-only preflight')
    if (args.restore and not (args.preflight or args.resume_application or args.check_continuation)
            or args.skip_system_backup and not args.preflight):
        ap.error('Only available for read-only preflight')
    progress=None
    try:
        with exclusive():
            if args.interactive:
                with Progress() as progress:
                    return run(args,progress)
            return run(args,Progress())
    except Exception as exc:
        if not args.interactive:
            raise
        message(failure_message(exc,getattr(progress,'stage','startup')),0x10)
        return 2


if __name__=='__main__':
    sys.exit(main())
