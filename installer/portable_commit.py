"""Normal-boot handoff and receipt verification for a new Sony transaction."""
import json
from pathlib import Path
import time
from first_install.archive import file_sha
from first_install.layout import WAMPY, WAMPY_SHA256
from native_recovery import HISTORY_NATIVE
from portable_contract import (APP, BOOT, CHECKS, LOCK, MODEL, RECOVERY, STOCK, SYSTEM, TARGET,
                               canonical, hash_guard, history_command, normal, need, sha, token)
from portable_package import write_new
from portable_player import audit_rx, basic, boot_only, unique, NoAdb, DiscoveryError
from portable_deploy import deploy
from portable_upgrade import verify_previous
from remix_release import prior_guard


def private_backup(d,work):
    dest=work/'sony-before'
    dest.mkdir()
    mapping={}
    for name in (APP, '/system/vendor/sony/plugins/platforms/libqeglfs.so',
                 '/system/vendor/sony/lib/libTunerPlayerService.so',
                 '/system/vendor/sony/lib/libAudioAnalyzerService.so'):
        digest=d.digest(name)
        if name in STOCK:
            need(digest==STOCK[name])
        path=dest/name.split('/')[-1]
        d.pull(name,path)
        need(file_sha(path)==digest)
        mapping[name]=digest
    write_new(dest/'checks.json',canonical(mapping))
    return mapping


def wait_player(adb,device_hash,prior_boot,ready_path,timeout=1200,*,first=False,progress=None):
    import subprocess
    if first:
        import re
        need(prior_boot is None and re.fullmatch(r'/contents/ZX300-FIRST-[a-f0-9]{16}/stage2-committed',ready_path))
    ready=('test ! -e /data/zx300-remix-first\n' if first else 'test -f /data/zx300-remix-first/complete\n')
    # Keep only fixed labels in memory. Never expose ADB output or change the
    # on-disk event sequence used to validate a continued first installation.
    matched=False
    last='未完成检查'
    def observation():
        return ('本轮曾匹配目标播放器' if matched else '本轮未匹配目标播放器')+'，'+last
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            d=unique(adb)
        except NoAdb:
            last='未检测到 ADB 设备'
        except (OSError,ValueError,subprocess.SubprocessError):
            last='无法确认 ADB 连接'
        else:
            if d.serial_digest!=device_hash:
                raise DiscoveryError('当前 ADB 设备与目标播放器不一致，已停止核验。请保留原事务，不要再次执行 Sony 更新。')
            matched=True
            if first and progress:
                progress.title='已找到原播放器，正在核验首装引导…\n更新中请勿操作，回到主界面后请关闭共享。'
            last='读取启动信息失败'
            try:
                boot=d.shell('cat /proc/sys/kernel/random/boot_id',timeout=10)
                last='启动会话未变化' if boot==prior_boot else '就绪检查未通过'
                if boot!=prior_boot:
                    # Classify the two stages of returning storage to Sony.
                    # Never change the USB mode or mount a volume from here.
                    status=d.shell(
                        'lun=$($B cat /sys/class/android_usb/android0/f_mass_storage/lun*/file)\n'
                        'if test -n "$lun"; then echo shared; exit 0; fi\n'
                        'if ! $B grep -Eq "^/emmc@contents /contents vfat rw," /proc/mounts; '
                        'then echo mounting; exit 0; fi\n'
                        +ready+'test -f '+ready_path+'\n'
                        'test "$(/bin/nvpflag -x fup)" = 0xFFFFFFFF\n'
                        'test "$(/bin/nvpflag -x fur)" = 0x4C504D43\n'
                        '$B grep -Eq "^/emmc@contents /contents vfat rw," /proc/mounts\n'
                        'test -z "$($B cat /sys/class/android_usb/android0/f_mass_storage/lun*/file)"\n'
                        'test -n "$($B pidof HgrmMediaPlayerApp)"\necho ready',10)
                    if status=='ready':
                        return d
                    if status=='shared':
                        last='USB 存储共享仍在使用'
                    elif status=='mounting':
                        last='共享已关闭，等待 Sony 挂载内置盘'
            except ValueError:
                pass  # The failed check is identified by its fixed label above.
            except (OSError,subprocess.SubprocessError):
                last='读取设备状态失败'
        if first and progress:
            progress.title=observation()+'\n更新中请勿操作，回到主界面后请关闭共享。'
        elif progress:
            tip=('请保持连接，无需重复关闭共享或重刷。' if last.startswith('共享已关闭')
                 else '回到主界面后请关闭 USB 共享，保持连接。')
            progress.title='已收到回执，'+last+'\n'+tip
        time.sleep(3)
    heading='等待超时，尚未核实首装引导。' if first else '等待播放器回连超时。'
    driver='并检查 ADB 驱动' if not matched and last=='未检测到 ADB 设备' else ''
    raise ValueError(heading+'\n最后一次检查时，'+observation()+'。\n'
                     '若仍显示更新条，请保持连接，不要重启或切换共享。\n'
                     '仅在回到主界面后关闭共享'+driver+'。请保留原事务，不要再次执行 Sony 更新。')


def installed_source(d,previous):
    p=verify_previous(previous)['profile']
    need(p['device_sha256']==d.serial_digest)
    facts=basic(d)
    need(facts['model']==p['model_id'],'当前机型与安装记录不一致')
    d.shell('test ! -e /contents/NW_WM_FW.UPG\ntest ! -L /contents/NW_WM_FW.UPG')
    for path,digest in p['normal'].items():
        need(d.digest(path)==digest)
    need(d.digest('/data/zx300-remix-first/receipt.json')==p['installed_receipt_sha256'])
    prior,count=audit_rx(d,p['usb_serial_sha256'],p['id'])
    need(prior.pop('boot')==p['normal']['/emmc@bootimg'] and prior==previous['prior'])
    need(d.digest('/'+CHECKS)==prior['checks'])
    d.shell('cd /\n$B sha256sum -c /'+CHECKS+' >/dev/null')
    digest=sha(d.raw('TX=/none\n'+HISTORY_NATIVE))
    need(digest==p['history_sha256'],'事务清单已变化')
    return dict(facts,transactions=count,history_sha256=digest,source='installed')


def _stage(d,work,target,name,data):
    path=work/name
    # The coordinator already saved request.txt before the Sony window.
    # Never re-create it, accept another request or overwrite a remote file.
    if name=='request.txt':
        need(path.is_file() and not path.is_symlink() and file_sha(path)==sha(data))
    else:
        write_new(path,data)
    dest=target+'/'+name
    d.shell('test ! -e '+dest+'\ntest ! -L '+dest)
    d.push(path,dest)
    need(d.digest(dest)==sha(data))


def complete_bootstrap(d,work,record,state,request,app_bundle,manifest,persist,
                       *,resume=False,check_only=False):
    """No flash entry here. Require both completed bootstrap stages before deploying."""
    ident=token(state['id'],16)
    challenge=token(state['nonce'])
    initial='/contents/ZX300-FIRST-'+ident
    tx='/contents/RX'+ident
    backup='/contents/ZX300-Remix-Bootstrap-Backup/'+challenge
    p=record['profile']
    facts=basic(d)
    need(facts['model']==p['model_id'],'当前机型与首装记录不一致')
    first=state['source']=='factory'
    need(d.serial_digest==p['device_sha256'])
    if first:
        from portable_factory import inspect_bootstrap, save_originals
        need(not resume and 'journal' not in record)
        need(sha(canonical(record['receipt']))==p['installed_receipt_sha256'])
        inspect_bootstrap(d,initial,state)
    need(facts['boot']!=state['boot'])
    need(d.digest(initial+'/challenge')==sha(challenge.encode()))
    need(d.digest(initial+'/bootstrap.UPG')==state['upg'])
    need(d.digest(backup+'/boot-before.img')==BOOT)
    if not first:
        history=history_command(record['journal']['remote'],initial)
        if resume:
            boot_only(d,ident,d.digest('/emmc@bootimg'))
            # This new RX is fully accounted for separately. All previous RX
            # entries still go through the original history and receipt checks.
            history=history.replace('if test "$d" = '+initial,
                                    'if test "$d" = '+tx+' || test "$d" = '+initial)
        need(sha(d.raw(history))==record['history_sha256'])
    check_boot=r'''
test -f "$FIRST/stage2-started"
test -f "$FIRST/stage2-committed"
test -f "$SAVED/wampy-installed"
test ! -L "$FIRST"
cd "$FIRST"
test -f generated.UPG
test -f steps/3.updateBootImg/boot
$B sha256sum -c boot-after.sha256 >/dev/null
$B sha256sum -c generated.sha256 >/dev/null
$B cmp generated.UPG "$ROOT_COPY"
size=$($B stat -c %s steps/3.updateBootImg/boot)
test "$size" -gt 0
test "$size" -le 16777216
test "$($B head -c "$size" /emmc@bootimg | $B sha256sum | $B cut -d " " -f1)" = "$($B sha256sum steps/3.updateBootImg/boot | $B cut -d " " -f1)"
'''
    arch=initial+'/completed-root.UPG'
    root_copy=arch if resume else '/contents/NW_WM_FW.UPG'
    d.shell('FIRST='+initial+'\nSAVED='+backup+'\nROOT_COPY='+root_copy+'\n'+check_boot)
    need(d.digest('/'+WAMPY)==WAMPY_SHA256 and d.digest(APP)==STOCK[APP])
    boot=d.digest('/emmc@bootimg')
    need(boot!=BOOT)
    for path,h in normal(boot).items():
        need(d.digest(path)==h)
    if first:
        if state['policy']=='full':
            need(d.digest(initial+'/system-before.img')==SYSTEM)
        need(facts['free']>=state['application']+16*1024**2)
        d.shell(LOCK+'\ntest ! -e '+arch+'\ntest ! -L '+arch+
                '\ntest ! -e '+tx+'\ntest ! -L '+tx+'\ntest ! -e /data/zx300-remix-native')
        if check_only:
            return
        save_originals(d,work,initial)
    if not resume:
        need(not check_only)
        d.pull(backup+'/boot-before.img',work/'stock-boot.img')
    else:
        need(not (work/'stock-boot.img').is_symlink())
        prior,count=audit_rx(d,p['usb_serial_sha256'],record['journal']['prior'],
                             new_boot_copy=(ident,boot))
        need(prior.pop('boot')==record['journal']['boot_backup_sha256']
             and prior==p['release']['prior'] and count<64)
        from portable_contract import restored_paths
        for path,h in restored_paths(record).items():
            need(d.digest(path)==h)
    need(file_sha(work/'stock-boot.img')==BOOT)
    if state['policy']=='full':
        need(d.digest(initial+'/system-before.img')==SYSTEM)
    need(facts['free']>=state['application']+16*1024**2)
    # Archive the generated second-stage root UPG only when it is identical
    # to this transaction's saved copy. Never reuse an old root for this.
    name='/contents/ZX300-Remix.request.'+ident
    if resume:
        boot_only(d,ident,boot)
        now=basic(d)
        need(now['boot']==facts['boot'] and now['model']==p['model_id'])
        if check_only:
            return
        persist('application-resuming')
    else:
        d.shell(LOCK+'\n'+
            'test ! -e '+arch+'\ntest ! -L '+arch+'\ntest ! -e '+name+'\ntest ! -e '+tx+
            '\n$B cmp '+initial+'/generated.UPG /contents/NW_WM_FW.UPG\n'
            '$B mv /contents/NW_WM_FW.UPG '+arch+'\n$B mkdir '+tx+
            '\n$B dd if=/emmc@bootimg of='+tx+'/boot-before.img bs=1048576\n$B sync')
    need(d.digest(tx+'/boot-before.img')==boot)
    _stage(d,work,tx,'request.txt',request)
    _stage(d,work,tx,'system-backup-policy',(state['policy']+'\n').encode())
    _stage(d,work,tx,'recovery-boot-id',(facts['boot']+'\n').encode())
    d.shell(LOCK+'\ntest ! -e '+name+'\ntest ! -L '+name+'\n$B cp '+tx+'/request.txt '+name+
            '\n$B cmp '+name+' '+tx+'/request.txt\n$B sync')
    state.update(application_boot=facts['boot'],application_boot_sha=boot)
    persist('application-staging')
    if first:
        result=deploy(d,app_bundle,work,ident,STOCK[APP],first=record['receipt'],model=p['model_id'])
        need(d.digest('/data/zx300-remix-first/receipt.json')==p['installed_receipt_sha256'])
        need(file_sha(work/'first-originals'/'receipt.json')==p['installed_receipt_sha256'])
    else:
        result=deploy(d,app_bundle,work,ident,STOCK[APP],model=p['model_id'])
    need(result['state']=='committed' and result['files']==len(manifest['files']))
    persist('application-committed')
    # The old RXP1 follows the same verified handoff as a native upgrade.
    # Never overwrite it. Keep its old identity and backup bytes intact.
    if not first:
        archive='/data/zx300-remix-verified-'+token(record['journal']['prior'],16)
    live='/data/zx300-remix-native'
    next_state='/data/zx300-remix-handoff-'+ident
    rows=[boot+'  '+tx+'/boot-before.img']
    rows.extend(h+'  '+tx+'/backup/'+str(i) for i,h in enumerate(result['originals']))
    if state['policy']=='full':
        need(d.digest(initial+'/system-before.img')==SYSTEM)
        # The single original is retained in the canonical RX backup directory.
        d.shell(LOCK+'\ntest ! -e '+tx+'/system-before.img\ntest ! -L '+tx+'/system-before.img\n'
                '$B mv '+initial+'/system-before.img '+tx+'/system-before.img\n$B sync')
        need(d.digest(tx+'/system-before.img')==SYSTEM)
        _stage(d,work,tx,'system-before.sha256',(SYSTEM+'  system-before.img\n').encode())
        _stage(d,work,initial,'system-backup-location',(tx+'/system-before.img\n').encode())
        rows.append(SYSTEM+'  '+tx+'/system-before.img')
    checks=token(manifest['files'][CHECKS]['sha256'])
    pending='RXP1\n'+ident+'\n'+challenge+'\n'+token(state['manifest'])+'\n'+checks+'\n'
    sums='\n'.join(rows)+'\n'
    need(d.digest('/'+CHECKS)==checks and d.digest(tx+'/request.txt')==sha(request))
    d.shell('cd /\n$B sha256sum -c /'+CHECKS+' >/dev/null')
    if first:
        ownership=('test ! -e '+live+'\ntest ! -L '+live+'\n'
                   'test -f /data/zx300-remix-first/complete\n'
                   +hash_guard('/data/zx300-remix-first/receipt.json',p['installed_receipt_sha256']))
        save_previous=''
    else:
        d.shell('TX='+tx+'\n'+prior_guard(p))
        ownership=('test ! -e '+archive+'\ntest ! -L '+archive+'\n'
                   +hash_guard(live+'/pending',sha(('RXP1\n{id}\n{nonce}\n{manifest}\n{checks}\n'.format(**p['release']['prior'])).encode())))
        save_previous='$B mv '+live+' '+archive+'\n$B sync\n'
    now=basic(d)
    need(now['boot']==facts['boot'] and now['model']==p['model_id'] and d.digest('/emmc@bootimg')==boot)
    persist('handoff-started')
    d.shell(LOCK+'\n'+
        'test ! -e '+next_state+'\ntest ! -L '+next_state+'\n'+ownership+
        '\ntest "$($B cat '+tx+'/state)" = committed\numask 077\n$B mkdir '+next_state+
        '\n$B printf %s \''+boot+'\n\' > '+next_state+'/boot.sha256\n$B printf %s \''+sums+'\' > '+next_state+'/backups.sha256\n'
        '$B printf %s \''+pending+'\' > '+next_state+'/pending\n$B sync\n'+
        hash_guard(next_state+'/pending',sha(pending.encode()))+'\n'+
        hash_guard(next_state+'/backups.sha256',sha(sums.encode()))+'\n'+
        hash_guard(next_state+'/boot.sha256',sha((boot+'\n').encode()))+
        '\n$B sha256sum -c '+next_state+'/backups.sha256 >/dev/null\n'+save_previous+
        'test ! -e '+live+'\ntest ! -L '+live+'\n$B mv '+next_state+' '+live+'\n$B sync')
    need(d.digest(live+'/pending')==sha(pending.encode()))
    if not first:
        need(d.digest(archive+'/backups.sha256')==p['release']['prior']['backups'])
    now=basic(d)
    need(now['boot']==facts['boot'] and now['model']==p['model_id'])
    persist('activation-intent')
    d.reboot()


def verified_install(d,state,profile,manifest):
    facts=basic(d)
    need(facts['model']==profile['model_id'],'当前机型与验收记录不一致')
    need(d.serial_digest==profile['device_sha256'] and facts['boot']!=state['boot']
         and facts['boot']!=state.get('application_boot'))
    ident=token(state['id'],16)
    prior,_=audit_rx(d,profile['usb_serial_sha256'],ident)
    boot=prior.pop('boot')
    need(boot==state['application_boot_sha'])
    for k in ('id','nonce','manifest','policy','upg'):
        need(prior[k]==state[k])
    need(prior['checks']==manifest['files'][CHECKS]['sha256'])
    fresh={k:profile[k] for k in ('usb_serial_sha256','device_sha256','installed_receipt_sha256',
                                     'model_id','recovery','history_schema','system_bytes')}
    fresh.update(id=ident,normal=normal(boot),history_sha256=sha(d.raw('TX=/none\n'+HISTORY_NATIVE)))
    result=dict(profile=fresh,prior=prior,verified=True,files=manifest['files'],version=TARGET)
    installed_source(d,result)
    d.shell('for f in /tmp/zx300-launcher.pid /tmp/zx300-wiliwili/pid; do '
            'read pid < "$f"; case "$pid" in ""|*[!0-9]*) exit 17;; esac; kill -0 "$pid"; done\n'
            'sony=$($B pidof HgrmMediaPlayerApp)\n'
            'case "$sony" in ""|*[!0-9]*) exit 17;; esac\n'
            '$B grep -Fq libzx300_display_r7.so /proc/"$sony"/maps')
    return result
