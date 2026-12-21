"""Normal-boot ADB deltas rooted in verified portable 1.3.

No firmware updater, recovery, boot-partition write, portable receipt change,
or download. The PC archive is private and is never part of the checkout.
"""
import argparse
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'installer'), str(ROOT/'tools')]
from first_install.layout import WAMPY, WAMPY_SHA256
from native_recovery import HISTORY_NATIVE
from portable_contract import APP, STOCK, CHECKS, sha, canonical, token, need, hash_guard
from portable_player import unique, basic, audit_rx
from portable_commit import installed_source
from portable_package import write_new
from portable_host import last_install, ledger
from portable_upgrade import verify_previous
from source_verify import (PATHS, PAN_PATHS, PAN_CLIENTS, ENTRY, ENTRY_PATHS, ENTRY_PAN_PATHS,
                           CATALOG_HELPERS, ENTRY_CATALOG_PATHS, absent_backup, row_paths)
import source_verify
import source_engine
import source_reconcile
import source_repair
import source_platform
import source_retained


def source_head():
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()
    head = token(git('rev-parse', 'HEAD'), 40)
    need(git('branch', '--show-current') == 'develop' and
         git('rev-parse', 'refs/remotes/origin/develop') == head and
         not git('status', '--porcelain'), 'Use a clean, fetched develop checkout')
    return head


def original(d):
    previous = last_install(ledger(d.serial_digest))
    need(previous and verify_previous(previous)['version'] == '1.3.0', 'Expected verified portable 1.3')
    need(previous['profile']['device_sha256'] == d.serial_digest)
    return previous


def retained_history(raw,approved,link):
    """An audited roll-back adds exactly one directory and pending hash.
    Match all of its entries, then require the complete original history.
    """
    _,state,_=paths(link['id'])
    extra=[(state+'\n').encode(), b'directory\n',
           (token(link['pending'])+'  '+state+'/pending\n').encode()]
    lines=raw.splitlines(keepends=True)
    for line in extra:
        need(line in lines, 'Missing evidence of rolled-back source attempt')
        lines.remove(line)
    need(sha(b''.join(lines))==approved, 'Unexpected additional installation history')
    return sha(raw)


def interrupted_guard(link):
    """A pre-write interruption can leave exactly one private pending marker."""
    stage,state,tx=paths(link['id'])
    pending=state+'/pending'
    return '\n'.join([
        'test ! -e '+stage, 'test ! -L '+stage, 'test ! -e '+tx, 'test ! -L '+tx,
        'test -d '+state, 'test ! -L '+state,
        'test "$($B stat -c %a:%u:%h '+state+')" = 700:0:2',
        'entries=$($B find '+state+' -mindepth 1 -maxdepth 1)',
        'test "$entries" = '+pending,
        'test -f '+pending, 'test ! -L '+pending,
        'test "$($B stat -c %a:%u:%h '+pending+')" = 600:0:1',
        hash_guard(pending,token(link['pending']))])


def without_interruption(raw,link):
    if link is None:
        return raw
    _,state,_=paths(link['id'])
    lines=raw.splitlines(keepends=True)
    for item in (state,'directory',token(link['pending'])+'  '+state+'/pending'):
        line=(item+'\n').encode('ascii')
        need(line in lines, 'Missing interrupted source evidence')
        lines.remove(line)
    return b''.join(lines)


def source_history(raw, baseline, sources, retained, interrupted=None, restores=()):
    """Reconcile every complete snapshot in memory. Never edit device history."""
    full = sha(raw)
    raw = without_interruption(raw,interrupted)
    restore_edges={r['anchor_id']:r for r in restores}
    need(len(restore_edges)==len(restores) and set(restore_edges)<={s['id'] for s in sources},
         'Unexpected restoration history edge')
    for link in reversed(sources):
        if link['id'] in restore_edges:
            raw=source_reconcile.without_history(raw,restore_edges.pop(link['id']))
        need(sha(raw) == link['history'], 'Previous verified history changed')
        _, state, _ = paths(link['id'])
        lines = raw.splitlines(keepends=True)
        expected = [state, 'directory'] + [
            token(link[key])+'  '+state+'/'+key for key in ('pending','result')]
        for line in expected:
            entry = (line+'\n').encode()
            need(entry in lines, 'Missing prior source evidence')
            lines.remove(entry)
        raw = without_interruption(b''.join(lines),link.get('interrupted'))
    if retained:
        retained_history(raw,baseline,retained)
    else:
        need(sha(raw)==baseline, 'Unexpected source history')
    return full


def source_checks(sources):
    """For host preflight and the locked engine. No path from the PC archive
    is interpolated into these commands other than a validated transaction ID."""
    for link in sources:
        if 'interrupted' in link:
            yield interrupted_guard(link['interrupted'])
        _, state, tx = paths(link['id'])
        checks = [(state+'/pending',link['pending']), (state+'/result',link['result']),
                  (tx+'/state',sha(b'committed\n')), (tx+'/engine-id',link['engine'])]
        checks += [(tx+'/backup/'+str(i)+('.absent' if r['before'] is None else ''),
                    sha(absent_backup(link['id'],i,r['path'])) if r['before'] is None else r['before'])
                   for i,r in enumerate(link['rows'])]
        lines = ['test -d '+p+'\ntest ! -L '+p for p in (state,tx,tx+'/backup')]
        lines += ['test ! -e '+state+'/enabled.saved','test ! -L '+state+'/enabled.saved']
        for i,row in enumerate(link['rows']):
            if row['before'] is None:
                path=tx+'/backup/'+str(i)
                lines += ['test ! -e '+path,'test ! -L '+path]
        for path, digest in checks:
            # Legacy adb rejects a 4 KiB shell request. Leave room for the
            # transport and Player.raw wrapper. Split only BETWEEN files.
            # identity() rejoins with LF, preserving pinned engine bytes.
            item = ['test -f '+path, 'test ! -L '+path, hash_guard(path,digest)]
            if len('\n'.join(lines + item).encode('ascii')) > 3600:
                yield '\n'.join(lines)
                lines = []
            lines.extend(item)
        yield '\n'.join(lines)


def check_rollback(d,prev,link):
    _,old_state,old_tx=paths(link['id'])
    need(d.digest(old_state+'/pending')==link['pending'])
    need(d.digest(old_tx+'/state')==sha(b'rolled-back\n'))
    need(d.digest(old_tx+'/engine-id')==sha((token(link['engine'])+'\n').encode()))
    d.shell('test ! -e '+old_state+'/enabled.saved\ntest ! -L '+old_state+'/enabled.saved\n'
            'test ! -e '+old_state+'/result\ntest ! -L '+old_state+'/result')
    # First migrations can use either the original or music-only layout.
    for i,path in enumerate(plan_paths(link)):
        need(d.digest(old_tx+'/backup/'+str(i))==prev['files'][path]['sha256'])


def link_proof(d,prev,meta):
    link = meta.get('retained')
    sources = meta.get('sources',[])
    restores=source_reconcile.linked(meta)
    baseline = prev['profile']['history_sha256']
    if not link and not sources and 'interrupted' not in meta:
        return baseline
    ids = [meta['id'],prev['prior']['id']] + [s['id'] for s in sources]
    ids.extend(s['interrupted']['id'] for s in sources if 'interrupted' in s)
    ids.extend(s['id'] for s in restores)
    if 'interrupted' in meta:
        ids.append(meta['interrupted']['id'])
        d.shell(interrupted_guard(meta['interrupted']))
    if link:
        ids.append(link['id'])
        check_rollback(d,prev,link)
    need(len(set(ids))==len(ids), 'Duplicate source transaction')
    for script in source_checks(sources):
        d.shell(script)
    for script in source_reconcile.checks(restores):
        d.shell(script)
    _,state,_=paths(meta['id'])
    raw=d.raw('TX='+state+'\n'+HISTORY_NATIVE)
    return source_history(raw,baseline,sources,link,meta.get('interrupted'),restores)


def predecessor_files(prev, meta):
    files = dict(prev['files'])
    files.update(source_platform.seed(sys.modules[__name__],prev,meta))
    for source in meta.get('sources',[]):
        names = row_paths(source['rows'])
        need((set(names) - set(CATALOG_HELPERS)) <= files.keys())
        for row in source['rows']:
            path = row['path']
            if row['before'] is None:
                need(names==ENTRY_CATALOG_PATHS and path in CATALOG_HELPERS and path not in files
                     and type(row['before_size']) is int and row['before_size']==0
                     and type(row['before_mode']) is int and row['before_mode']==0
                     and row['mode']==0o755, 'Invalid newly introduced source file')
                old = {}
            else:
                need(path in files, 'Missing source predecessor')
                old = files[path]
                need((old['sha256'],old['size'],old['mode'])==
                     (row['before'],row['before_size'],row['before_mode']))
            files[path] = dict(old,sha256=token(row['after']),size=row['size'],mode=row['mode'])
    return files


def admit_before(d,prev,meta):
    if 'retained' not in meta and not meta.get('sources'):
        return installed_source(d,prev)
    facts,count=check_prior(d,prev,meta['id'],meta)
    need(d.digest('/'+CHECKS)==predecessor_files(prev,meta)[CHECKS]['sha256'])
    d.shell('cd /\n$B sha256sum -c /'+CHECKS+' >/dev/null',600)
    return dict(facts,transactions=count)


def previous_rollback(d,work):
    prev,meta=load_plan(d,work)
    need('retained' not in meta and 'sources' not in meta)
    need(readfile(work/'rollback-checked')==sha(readfile(work/'plan.json')).encode())
    engine=sha(json.dumps(meta['rows'],sort_keys=True).encode())
    link = dict(id=meta['id'],pending=meta['pending'],engine=engine,
                plan=sha(readfile(work/'plan.json')))
    if 'layout' in meta:
        link['layout'] = meta['layout']
    return link


def identity(previous, ident, rollback=False, history=None, sources=(), interrupted=None, restores=(), platform_current=None, platform_rollback=False):
    p = previous['profile']
    # Execute inside a subshell. The engine owns the two independent locks.
    # Only the current source state is excluded, never another transaction.
    lines = [
        'test "$($B cat /sys/class/power_supply/usb/online)" = 1',
        'test "$($B cat /sys/class/power_supply/battery/capacity)" -ge 50',
        'test "$(/bin/nvpflag -x fup)" = 0xFFFFFFFF',
        'test "$(/bin/nvpflag -x fur)" = 0x4C504D43',
        'test "$(/bin/nvpstr ufn)" = NW_WM_FW',
        'test ! -e /contents/NW_WM_FW.UPG && test ! -L /contents/NW_WM_FW.UPG || exit 60',
        'test -f /data/zx300-remix-first/complete',
        'test ! -e /data/zx300-remix-first/rolled-back',
        'test "$($B readlink /emmc@android)" = /dev/block/mmcblk0p19',
        '$B grep -Eq "^/emmc@android /system ext4 ro," /proc/mounts',
        '$B grep -Eq "^/emmc@contents /contents vfat rw," /proc/mounts',
        f"$B grep -Eq '(^| )icx_pm_helper[.]icx_modelid={p['model_id']}( |$)' /proc/cmdline",
        'test "$($B sed \'s/^command: ZX300NativeUI$/command: HgrmMediaPlayerApp/\' '+APP+
        ' | $B sha256sum | $B cut -d " " -f1)" = '+STOCK[APP],
        hash_guard('/'+WAMPY+'.zx300-original', WAMPY_SHA256),
        hash_guard('/data/zx300-remix-first/receipt.json', p['installed_receipt_sha256']),
        hash_guard('/emmc@recovery', p['recovery']['/emmc@recovery']),
        hash_guard('/data/zx300-remix-native/backups.sha256', previous['prior']['backups']),
        'cd /',
        '$B sha256sum -c /data/zx300-remix-native/backups.sha256 >/dev/null',
    ]
    normal=source_platform.normal(sys.modules[__name__],previous,sources)
    if platform_current:
        normal.pop(source_platform.ABS)
        lines.append(source_platform.current_guard(sys.modules[__name__],previous,platform_current,platform_rollback))
    lines.extend(hash_guard(path,value) for path,value in sorted(normal.items()))
    for link in sources:
        if link.get("platform_transition"):
            lines.append(source_retained.committed_guard(sys.modules[__name__],link["platform_transition"],link["id"],link["rows"],link["pending"],link["platform_inodes"]))
    lines.extend([f'TX=/data/zx300-remix-source-{token(ident,16)}',
                  'actual=$(\n'+HISTORY_NATIVE+' | $B sha256sum | $B cut -d " " -f1\n)',
                  'test "$actual" = '+token(history or p['history_sha256'])])
    lines.extend(source_checks(sources))
    lines.extend(source_reconcile.checks(restores))
    if interrupted is not None:
        lines.append(interrupted_guard(interrupted))
    if not rollback:
        checks = sources[-1]['rows'][-1]['after'] if sources else previous['prior']['checks']
        lines.extend([hash_guard('/'+CHECKS, checks),
                      '$B sha256sum -c /'+CHECKS+' >/dev/null'])
    return '\n'.join(lines)


def plan_paths(meta):
    # Unversioned plans predate the opt-in radio update. Never infer this
    # choice from extra build files, missing files or row counts.
    if 'layout' not in meta:
        return PATHS
    if meta['layout'] == source_platform.LAYOUT:
        return source_platform.paths(ENTRY_PATHS)
    if meta['layout'] == 'entry-v1':
        return ENTRY_PATHS
    if meta['layout'] == 'entry-catalog-v1':
        need(meta.get('sources'), 'Catalog experiment requires a verified source predecessor')
        return ENTRY_CATALOG_PATHS
    need(meta['layout'] in ('pan-v1', 'entry-pan-v1') and meta.get('sources'),
         'PAN requires a verified source predecessor')
    return ENTRY_PAN_PATHS if meta['layout']=='entry-pan-v1' else PAN_PATHS


def check_pan_idle(d):
    need(d.shell('(\n'+source_engine.PAN_IDLE+'\n) && echo idle || echo busy')=='idle',
         'Disconnect the PAN hotspot, stop scans and exit the music app before updating both clients')


def payload(previous, meta, inputs):
    ident, commit, challenge = meta['id'], meta['commit'], meta['challenge']
    targets = plan_paths(meta)
    need(len(inputs) == len(targets)-2 and all(isinstance(b, bytes) and 0 < len(b) < 12*1024**2 for b in inputs))
    for path, data in zip(targets, inputs):
        if path == ENTRY:
            need(data.startswith(b'#!/bin/sh\n') and b'\r' not in data and b'\0' not in data
                 and b'sony-cloud-body.js' in data and b'wiliwili' not in data,
                 'Expected the music-only Sony dispatch script')
            continue
        if path == PATHS[2]:
            continue
        need(data[:6] == b'\x7fELF\x01\x01' and data[18:20] == b'\x28\x00'
             and int.from_bytes(data[36:40], 'little') & 0x400, 'Require ARM hard-float binaries')
        if path in PAN_CLIENTS:
            need(b'ZX300_PAN_KEYS' in data and (b'ZX300_A2DP_PEER' in data)==(path==PAN_CLIENTS[1]),
                 'Expected the matching PAN and PAN + audio clients')
        if path == CATALOG_HELPERS[0]:
            need(all(marker in data for marker in (b'/dev/fuse\0',b'/contents/MUSIC/ZXStream-XXXXXX\0',
                 b'ready %s/%s %u\n\0',b'draining %u %u\n\0'))
                 and b'CATALOG_START\0' not in data, 'Expected the catalog FUSE reader protocol')
        if path == CATALOG_HELPERS[1]:
            need(all(marker in data for marker in (b'CATALOG_START\0',b'CATALOG_SCANNER_READY\0',
                 b'MediaScanner8ScanFileE',b'GetIdByFilePathE',b'getsockopt\0',b'/proc/self/mounts\0'))
                 and b'ready %s/%s %u\n\0' not in data, 'Expected the private-channel Sony catalog indexer')
    need(b'ZRAM_BOOT' in inputs[3] and b'RUST_LITE_PRESSURE' in inputs[3])
    need(b'ZX300NativeCloud.qml' in inputs[2] and b'visibleArtRows' in inputs[2])
    sources = meta.get('sources',[])
    if sources:
        need(b'ZRAM_BOOT disabled-by-build' in inputs[3] and b'/dev/block/zram0' not in inputs[3],
             'Expected the Rust launcher with zram initialization excluded')
    before = predecessor_files(previous,meta)
    lab_markers=(b'sony-catalog/',b'sony-stream-catalog-reader',b'sony-catalog-indexer')
    lab_runtime=any(marker in inputs[3] for marker in lab_markers) or b'ZX300SonyPlaybackSession' in inputs[2]
    if targets == ENTRY_CATALOG_PATHS or lab_runtime:
        need(all(marker in inputs[3] for marker in lab_markers)
             and b'ZX300SonyPlaybackSession' in inputs[2], 'Expected the paired Sony catalog lab build')
        need(targets==ENTRY_CATALOG_PATHS or all(path in before and before[path]['mode']==0o755
             and before[path]['size']>0 for path in CATALOG_HELPERS),
             'Catalog runtime requires --with-catalog or a verified helper predecessor')
    restores=source_reconcile.linked(meta)
    verifier = source_verify.generate(ident, commit, previous, targets, meta['boot'], challenge, sources,
                                      **({'restores':restores} if restores else {}),
                                      **({"platform":meta["platform_transition"]} if meta.get("platform_transition") else {}))
    artifacts = dict(zip(targets, [*inputs, verifier]))
    if ENTRY in targets:
        need(before[ENTRY]['mode']==0o755 and before[ENTRY]['size']>0, 'Expected executable Sony dispatch')
    if targets in (PAN_PATHS, ENTRY_PAN_PATHS):
        need(all(before[path]['mode']==0o755 and before[path]['size']>0 for path in PAN_CLIENTS),
             'Expected two installed executable PAN clients')
    inventory = dict(before)
    for path, data in artifacts.items():
        if path not in inventory:
            need(targets==ENTRY_CATALOG_PATHS and path in CATALOG_HELPERS, 'Unplanned source addition')
            inventory[path] = dict(mode=0o755)
        inventory[path] = dict(inventory[path], sha256=sha(data), size=len(data))
    checks = ''.join(row['sha256']+'  /'+key+'\n' for key,row in sorted(inventory.items())
                     if key != CHECKS).encode('ascii')
    artifacts[CHECKS] = checks
    pending = f'ZXS1\n{ident}\n{commit}\n{challenge}\n{sha(checks)}\n'.encode('ascii')
    rows = []
    for path in targets:
        old, data = before.get(path), artifacts[path]
        if old is None:
            need(targets==ENTRY_CATALOG_PATHS and path in CATALOG_HELPERS, 'Unplanned source addition')
            old = dict(sha256=None,mode=0,size=0)
        rows.append(dict(path=path, before=old['sha256'], before_mode=old['mode'],
                         before_size=old['size'], after=sha(data), size=len(data),
                         mode=0o755 if path in CATALOG_HELPERS else old['mode']))
    return artifacts, pending, rows


def paths(ident):
    token(ident,16)
    return ('/tmp/zx-source-'+ident, '/data/zx300-remix-source-'+ident,
            '/system/vendor/rockbox-zx300/source-'+ident)


def check_prior(d, previous, ident, meta, platform_rollback=False):
    facts = basic(d)
    p = previous['profile']
    need(p['device_sha256'] == d.serial_digest and facts['model'] == p['model_id'])
    prior, count = audit_rx(d, p['usb_serial_sha256'], p['id'])
    need(prior.pop('boot') == p['normal']['/emmc@bootimg'] and prior == previous['prior'])
    linked=link_proof(d,previous,meta)
    # The legacy adb shell rejects commands over 4 KiB. Split the host
    # probes only. apply_guards still runs them together under both locks.
    if meta.get("platform_transition") or any(s.get("platform_transition") for s in meta.get("sources",[])):
        d.shell(identity(previous,ident,rollback=True,history=linked,sources=meta.get("sources",[]),
            platform_current=meta if meta.get("platform_transition") else None,platform_rollback=platform_rollback),600)
    else:d.shell(identity(previous, ident, rollback=True, history=linked), 600)
    if 'interrupted' in meta:
        d.shell(interrupted_guard(meta['interrupted']))
    return facts, count


def readfile(path):
    need(path.is_file() and not path.is_symlink())
    return path.read_bytes()


def verified_link(work, meta):
    """Rebuild the host proofs from the archived transaction, never mint them."""
    plan = sha(readfile(work/'plan.json'))
    need(readfile(work/'apply-checked') == plan.encode())
    request = canonical(dict(boot=meta['boot'],engine=sha(readfile(work/'apply.sh'))))
    need(readfile(work/'apply-requested') == request == readfile(work/'apply-reboot'))
    need(not list(work.glob('rollback*')), 'Preserve the previous rollback for review')
    result = readfile(work/'result')
    boot = result.splitlines()[-1].decode('ascii')
    need(str(uuid.UUID(boot))==boot and uuid.UUID(boot).int and boot!=meta['boot'])
    header = 'ZXS-R1\n{id}\n{commit}\n{challenge}\n'.format(**meta)
    need(result==(header+meta['rows'][-1]['after']+'\n'+boot+'\n').encode())
    proof = json.loads(readfile(work/'apply-verified.json'))
    history = token(proof['history'])
    need(proof==dict(phase='verified',id=meta['id'],parent=meta['parent'],
                     source_commit=meta['commit'],history=history,installed=plan,
                     system_backup=meta['system_backup']))
    engine = sha(json.dumps(meta['rows'],sort_keys=True).encode())
    link=dict(folder=work.name,id=meta['id'],plan=plan,history=history,rows=meta['rows'],
              pending=meta['pending'],result=sha(result),engine=sha((engine+'\n').encode()))
    if 'interrupted' in meta:
        link['interrupted']=meta['interrupted']
    if meta.get('restores'):
        link['restores']=source_reconcile.linked(meta)
    if meta.get('platform_transition'):
        link['platform_transition']=meta['platform_transition']
        link["platform_inodes"]=source_retained.local(sys.modules[__name__],work,meta,required=True)
    if meta.get('lateboot_edges'):
        link['lateboot_edges']=meta['lateboot_edges']
    return link


def verified_parent(d,work,folder,previous,depth=0):
    need(depth<16 and isinstance(folder,str) and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._-]*',folder),
         'Expected a local sibling source archive')
    directory=work.parent/folder
    need(directory.is_dir() and not directory.is_symlink() and directory.resolve()==directory
         and directory!=work)
    _,meta=load_plan(d,directory,previous,depth+1)
    return meta.get('sources',[])+[verified_link(directory,meta)],meta.get('retained')


def source_folders(d,meta):
    folders=d.shell('for x in /system/vendor/rockbox-zx300/source-* /data/zx300-remix-source-*; do '
                    'if test -e "$x" || test -L "$x"; then test ! -L "$x"; test -d "$x"; echo "$x"; fi; done')
    links=meta.get('sources',[])+([meta['retained']] if 'retained' in meta else [])
    expected={p for link in links for p in paths(link['id'])[1:]}
    for entry in [*links,meta]:
        if 'interrupted' in entry:
            expected.add(paths(entry['interrupted']['id'])[1])
    need(set(folders.splitlines())==expected, 'Preserve unknown source transactions')
    restores=source_reconcile.linked(meta)
    folders=d.shell('for x in /system/vendor/rockbox-zx300/restore-* /data/zx300-remix-restore-*; do '
                    'if test -e "$x" || test -L "$x"; then test ! -L "$x"; test -d "$x"; echo "$x"; fi; done')
    expected={p for link in restores for p in source_reconcile.paths(link['id'])[1:]}
    need(set(folders.splitlines())==expected, 'Preserve unknown restoration transactions')


def interrupted_link(work,folder,prev,meta):
    """Reproduce a pre-write request from an earlier boot, without changing it.

    Both plans must have the same exact verified parent, payload and policy.
    Only one uncommitted edge immediately after that parent is supported.
    """
    need(meta.get('sources') and isinstance(folder,str) and
         re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._-]*',folder))
    archive=work.parent/folder
    need(archive!=work and archive.is_dir() and not archive.is_symlink() and archive.resolve()==archive)
    expected={'plan.json','build.json','pending','originals','new','apply.sh','apply-requested'}
    need({p.name for p in archive.iterdir()}==expected, 'Expected only a pre-write archive')
    for name in ('originals','new'):
        sub=archive/name
        need(sub.is_dir() and sub.resolve()==sub and not sub.is_symlink())
        need({p.name for p in sub.iterdir()}=={str(i) for i in range(len(plan_paths(meta)))})
    data=readfile(archive/'plan.json')
    old=json.loads(data)
    need(canonical(old)==data and 'interrupted' not in old)
    for key in ('parent','sources','retained','layout','commit','system_backup','restores'):
        need(old.get(key)==meta.get(key), 'Interrupted request belongs to another installation')
    need(old['parent']==sha(canonical(prev)) and old['system_backup']=='explicit-skip')
    need(old['id']!=meta['id'] and old['challenge']!=meta['challenge'])
    need(old['boot']!=meta.get('boot') and str(uuid.UUID(old['boot']))==old['boot'])
    check_artifacts(archive,prev,old)
    history=token(old['sources'][-1]['history'])
    # A later pending-only attempt must retain its already verified restore edge.
    restores=source_reconcile.linked(old)
    if restores:
        history=restores[-1]['history'] if old['sources'][-1]['id']==restores[-1]['anchor_id'] else history
    guards=identity(prev,old['id'],False,history,old['sources'],restores=restores)
    guards+='\ntest "$($B cat /proc/sys/kernel/random/boot_id)" = '+old['boot']
    code=source_engine.generate(old['id'],old['rows'],guards,old['pending'])
    need(readfile(archive/'apply.sh')==code, 'Original engine mismatch')
    request=canonical(dict(boot=old['boot'],engine=sha(code)))
    need(readfile(archive/'apply-requested')==request,'Original request mismatch')
    return dict(folder=folder,id=old['id'],plan=sha(data),pending=old['pending'],
                engine=sha(code),request=sha(request),transactions=old['transactions'],
                boot=old['boot'],build=sha(readfile(archive/'build.json')))


def check_interruption(meta,build):
    link=meta['interrupted']
    need(link['boot']!=meta['boot'] and link['transactions']==meta['transactions']
         and link['build']==sha(build),'Expected a different boot and the same build and RX history')


def source_entry(commit):
    # Read a tracked LF blob, independent of Windows autocrlf and stale builds.
    return subprocess.check_output(['git','show',token(commit,40)+':tools/zx300_sony_cloud_entry.sh'],cwd=ROOT)


def prepare(d, work, build, commit, retained=None, verified=None, *, with_pan=False, interrupted=None,
            with_catalog=False, after_restore=None, repair_after=None, with_platform=False):
    need(not with_platform or repair_after is not None,"Platform replacement requires the explicit repair parent")
    if repair_after is not None:
        need(retained is None and verified is None and not with_pan and not with_catalog
             and interrupted is None and after_restore is None, "Repair uses its explicit observation only")
        return source_repair.prepare(sys.modules[__name__],d,work,build,commit,repair_after,platform=with_platform)
    need(after_restore is None or (verified is not None and retained is None and interrupted is None),
         'A restoration edge requires its verified source predecessor')
    need(not with_pan or (verified is not None and retained is None),
         '--with-pan requires --after-verified')
    need(not with_catalog or (verified is not None and retained is None and not with_pan and interrupted is None),
         '--with-catalog requires --after-verified, without PAN or interrupted migration')
    need(not work.exists() and not work.is_symlink(), 'Do not overwrite a source transaction')
    need(ROOT not in work.parents, 'Keep device archives outside the repository')
    need(token(commit,40) == source_head())
    previous = original(d)
    targets = ENTRY_CATALOG_PATHS if with_catalog else ENTRY_PAN_PATHS if with_pan else ENTRY_PATHS
    script = source_entry(commit)
    inputs = [script if n == ENTRY else readfile(build/Path(n).name) for n in targets[:-2]]
    proof = json.loads(readfile(build/'build.json'))
    proof[Path(ENTRY).name] = {'bytes':len(script),'sha256':sha(script)}
    need(proof['source_commit'] == commit)
    for n, data in zip(targets,inputs):
        need(proof[Path(n).name] == {'bytes':len(data),'sha256':sha(data)})
    ident = secrets.token_hex(8)
    meta = dict(id=ident, commit=commit, challenge=secrets.token_hex(32),
                parent=sha(canonical(previous)), system_backup='explicit-skip')
    need(retained is None or verified is None)
    if verified is not None:
        need(verified.parent==work.parent, 'Keep verified source archives side by side')
        sources, rollback = verified_parent(d,work,verified.name,previous)
        meta['sources']=sources
        if sources[-1].get('lateboot_edges'):
            meta['source_schema']=source_repair.SCHEMA
            meta['lateboot_edges']=sources[-1]['lateboot_edges']
        if sources[-1].get('restores'):
            meta['restores']=sources[-1]['restores']
        if rollback:
            meta['retained']=rollback
        if after_restore is not None:
            need(after_restore.parent==work.parent and not meta.get('restores'),
                 'Keep a single restoration archive beside its source archives')
            meta['restores']=[source_reconcile.verify_archive(after_restore,previous,sources)]
    if retained is not None:
        meta['retained']=previous_rollback(d,retained)
    meta['layout'] = 'entry-catalog-v1' if with_catalog else 'entry-pan-v1' if with_pan else 'entry-v1'
    if with_pan or with_catalog:
        check_pan_idle(d)
    if with_catalog:
        d.shell(source_engine.CATALOG_IDLE)
    if interrupted is not None:
        need(verified is not None and interrupted.parent==work.parent and not with_pan)
        check_pan_idle(d)
        meta['interrupted']=interrupted_link(work,interrupted.name,previous,meta)
        d.shell(interrupted_guard(meta['interrupted']))
    source_folders(d,meta)
    facts=admit_before(d,previous,meta)
    meta['boot']=facts['boot']
    artifacts, pending, rows = payload(previous, meta, inputs)
    meta['rows'] = rows
    meta['pending'] = sha(pending)
    meta['transactions'] = facts['transactions']
    if interrupted is not None:
        check_interruption(meta,canonical(proof))
    d.shell(identity(previous,ident,True,link_proof(d,previous,meta),
                     restores=source_reconcile.linked(meta)),600)
    space = [int(n) for n in d.shell('for x in /tmp /data /system; do $B df -k "$x" | $B awk \'END{print $4}\'; done').split()]
    size = sum(r['size']+r['before_size'] for r in rows)
    need(len(space)==3 and space[0]*1024 > size+4*1024**2 and space[1]>=1024
         and space[2]*1024 > 3*size+16*1024**2, 'Not enough free space')
    work.mkdir(parents=True)
    (work/'originals').mkdir()
    (work/'new').mkdir()
    for i,row in enumerate(rows):
        path = row['path']
        dest = work/'originals'/str(i)
        if row['before'] is None:
            d.shell('test ! -e /'+path+'\ntest ! -L /'+path)
            write_new(dest.with_name(dest.name+'.absent'),absent_backup(ident,i,path))
        else:
            d.pull('/'+path,dest)
            need(sha(readfile(dest))==row['before'] and dest.stat().st_size==row['before_size'])
        write_new(work/'new'/str(i),artifacts[path])
    write_new(work/'pending',pending)
    write_new(work/'build.json',canonical(proof))
    write_new(work/'plan.json',canonical(meta))
    print('SOURCE_PREPARED',ident,'RX',facts['transactions'],'verified originals',
          sum(row['before'] is not None for row in rows),flush=True)
    if with_catalog:
        print('SOURCE_ABSENCE_PROOFS',sum(row['before'] is None for row in rows),flush=True)


def load_plan(d,work,previous=None,depth=0):
    prev = original(d) if previous is None else previous
    meta = json.loads(readfile(work/'plan.json'))
    need(meta['parent']==sha(canonical(prev)) and meta['system_backup']=='explicit-skip')
    if 'sources' in meta:
        need(isinstance(meta['sources'],list) and 1<=len(meta['sources'])<=16)
        if meta.get('repair_parent'):
            sources, rollback = source_repair.direct_parent(sys.modules[__name__],work,prev,meta,depth)
        else:
            sources, rollback = verified_parent(d,work,meta['sources'][-1]['folder'],prev,depth)
        need(meta['sources']==sources and meta.get('retained')==rollback,
             'Verified source chain differs from the archived plans')
    if 'interrupted' in meta:
        link=meta['interrupted']
        need(link==interrupted_link(work,link['folder'],prev,meta))
        check_interruption(meta,readfile(work/'build.json'))
    for restore in source_reconcile.linked(meta):
        prefix=[]
        for source in meta['sources']:
            prefix.append(source)
            if source['id']==restore['anchor_id']:break
        need(source_reconcile.verify_archive(work.parent/restore['folder'],prev,prefix)==restore,
             'Verified restoration differs from the archived proof')
    check_artifacts(work,prev,meta)
    source_repair.validate(sys.modules[__name__],work,prev,meta)
    source_platform.validate(sys.modules[__name__],work,prev,meta)
    return prev, meta


def check_artifacts(work,prev,meta):
    targets = plan_paths(meta)
    need(row_paths(meta['rows']) == targets)
    inputs = [readfile(work/'new'/str(i)) for i in range(len(targets)-2)]
    assets, pending, rows = payload(prev, meta, inputs)
    need(meta['rows']==rows and readfile(work/'pending')==pending and sha(pending)==meta['pending'])
    for i, row in enumerate(rows):
        original=work/'originals'/str(i)
        if row['before'] is None:
            need(not original.exists() and not original.is_symlink())
            need(readfile(original.with_name(original.name+'.absent'))==absent_backup(meta['id'],i,row['path']))
        else:
            need(sha(readfile(original))==row['before'])
        need(readfile(work/'new'/str(i))==assets[row['path']])
    proof=json.loads(readfile(work/'build.json'))
    need(proof['source_commit']==meta['commit'])
    for path, data in zip(targets,inputs):
        need(proof[Path(path).name]=={'bytes':len(data),'sha256':sha(data)})


def put(d, local, remote):
    d.shell('test ! -e '+remote+'\ntest ! -L '+remote)
    d.push(local,remote)
    need(d.digest(remote) == sha(readfile(local)))


def marker(work,name,text):
    path = work/name
    if path.exists():
        need(readfile(path)==text)
    else:
        write_new(path,text)


def run_engine(d,stage,code):
    path=stage+'/engine.sh'
    # The stock adb daemon passes an open socket on fd 9. Preserve it on
    # a free descriptor in just this child, so the engine can own 9. Never
    # redirect a lock, property workspace or an unrecognized descriptor.
    command = hash_guard(path,sha(code))+'\n'+r'''ENGINE='''+path+r'''
if test -L /proc/self/fd/9; then
    case "$($B readlink /proc/self/fd/9)" in socket:\[*) ;; *) exit 51;; esac
    case "${ANDROID_PROPERTY_WORKSPACE:-}" in 5,*|9,*) exit 52;; esac
    test ! -L /proc/self/fd/5
    $B sh "$ENGINE" 5>&9 9>&-
else
    $B sh "$ENGINE"
fi'''
    return d.shell(command,900)


def resume_staged(d,work):
    """Only the same boot, same byte stream, before the first system write."""
    prev, meta = load_plan(d,work)
    ident=meta['id']
    stage,state,tx=paths(ident)
    need(not (work/'apply-checked').exists() and not (work/'apply-reboot').exists())
    requested=json.loads(readfile(work/'apply-requested'))
    need(requested['boot']==meta['boot'] and d.digest(state+'/pending')==meta['pending'])
    d.shell('test ! -e '+tx+'\ntest ! -L '+tx+'\ntest ! -e '+state+'/enabled.saved\n'
            'test -f /data/rockbox-zx300/enabled\ntest ! -e '+state+'/result\n'
            'test "$($B cat /proc/sys/kernel/random/boot_id)" = '+meta['boot'])
    guards=apply_guards(d,prev,meta,False,work)
    code=source_platform.engine(sys.modules[__name__],meta,guards)
    need(code==readfile(work/'apply.sh') and sha(code)==requested['engine'])
    need(d.digest(stage+'/engine.sh')==sha(code))
    for row in meta['rows']:
        need(d.digest(stage+'/new/'+row['path'])==row['after'])
        if row['before'] is None:
            d.shell('test ! -e /'+row['path']+'\ntest ! -L /'+row['path'])
        else:
            need(d.digest('/'+row['path'])==row['before'])
    facts,count=check_prior(d,prev,ident,meta)
    need(count==meta['transactions'] and facts['boot']==meta['boot'])
    print('SOURCE_RESUME_CHECKED',ident,flush=True)
    result=run_engine(d,stage,code)
    need(result.endswith('SOURCE_COMMITTED'))
    print('SOURCE_COMMITTED',flush=True)
    activation_checks(d,work,meta,False)


def apply_guards(d,prev,meta,rollback,work=None):
    guards=identity(prev,meta['id'],rollback,link_proof(d,prev,meta),
                    meta.get('sources',[]),meta.get('interrupted'),source_reconcile.linked(meta),
                    **({"platform_current":meta,"platform_rollback":rollback} if meta.get("platform_transition") else {}))
    if not rollback:
        guards+='\ntest "$($B cat /proc/sys/kernel/random/boot_id)" = '+meta['boot']
        if 'interrupted' in meta:
            guards+='\n'+source_engine.PAN_IDLE
        if meta.get('repair_parent'):
            need(work is not None, 'Repair guards require the exact local archive')
            guards+='\n'+source_repair.live_guards(sys.modules[__name__],work,prev,meta)
    return guards


def migrate(d, work, rollback):
    prev, meta = load_plan(d,work)
    targets = plan_paths(meta)
    if targets in (PAN_PATHS, ENTRY_PAN_PATHS, ENTRY_CATALOG_PATHS) or ('interrupted' in meta and not rollback):
        check_pan_idle(d)
    if targets == ENTRY_CATALOG_PATHS:
        d.shell(source_engine.CATALOG_IDLE)
    ident = meta['id']
    stage, state, tx = paths(ident)
    pending = meta['pending']
    if rollback:
        need(d.digest(state+'/pending') == pending)
        facts,count = check_prior(d,prev,ident,meta,platform_rollback=True)
        need(count==meta['transactions'])
        stage += '-undo-'+secrets.token_hex(4)
    else:
        need(meta['commit']==source_head())
        if ENTRY in targets:
            need(meta['rows'][targets.index(ENTRY)]['after']==sha(source_entry(meta['commit'])),
                 'Sony dispatch must match the pinned checkout')
        source_folders(d,meta)
        facts = admit_before(d,prev,meta)
        need(facts['boot']==meta['boot'] and facts['transactions']==meta['transactions'])
        d.shell('test ! -e '+tx+'\ntest ! -L '+tx)
    if not rollback:
        need(not (work/'apply-requested').exists(), 'Transaction already requested')
    guards = apply_guards(d,prev,meta,rollback,work)
    code = source_platform.engine(sys.modules[__name__],meta,guards,rollback)
    tag = 'rollback' if rollback else 'apply'
    script = work/(tag+'.sh')
    marker(work,script.name,code)
    print('SOURCE_CHECKED',tag,'prior-chain',meta['transactions'],flush=True)
    d.shell('umask 077\n$B mkdir '+stage)
    put(d,script,stage+'/engine.sh')
    d.shell('$B sh -n '+stage+'/engine.sh')
    if not rollback:
        d.shell('umask 077\n$B mkdir -p '+stage+'/new/system/vendor/rockbox-zx300/network')
        if meta.get('platform_transition'):d.shell('$B mkdir -p '+stage+'/new/system/vendor/sony/plugins/platforms')
        for i,row in enumerate(meta['rows']):
            put(d,work/'new'/str(i),stage+'/new/'+row['path'])
        d.shell('$B sh -n '+stage+'/new/'+targets[-2])
        if ENTRY in targets:
            d.shell('$B sh -n '+stage+'/new/'+ENTRY)
        d.shell('umask 077\n$B mkdir '+state)
        put(d,work/'pending',state+'/pending')
        d.shell('$B chmod 600 '+state+'/pending\n$B sync')
    marker(work,tag+'-requested',canonical(dict(boot=facts['boot'],engine=sha(code))))
    print('SOURCE_RUNNING',tag,flush=True)
    result = run_engine(d,stage,code)
    status = 'SOURCE_ROLLED_BACK' if rollback else 'SOURCE_COMMITTED'
    need(result.endswith(status),'Check source transaction state before any further action')
    print(status,flush=True)
    activation_checks(d,work,meta,rollback)


def activation_checks(d,work,meta,rollback):
    _, state, tx = paths(meta['id'])
    if 'interrupted' in meta:
        d.shell(interrupted_guard(meta['interrupted']))
    need(d.digest(state+'/pending')==meta['pending'])
    d.shell('test -f /data/rockbox-zx300/enabled\ntest ! -e '+state+'/enabled.saved\n'
            '$B grep -Eq "^/emmc@android /system ext4 ro," /proc/mounts\n'
            'cd /\n$B sha256sum -c /'+CHECKS+' >/dev/null',600)
    for i,row in enumerate(meta['rows']):
        if rollback and row['before'] is None:
            d.shell('test ! -e /'+row['path']+'\ntest ! -L /'+row['path'])
        else:
            need(d.digest('/'+row['path']) == row['before' if rollback else 'after'])
        if not rollback or row['before'] is None:
            backup=tx+'/backup/'+str(i)
            if row['before'] is None:
                need(d.digest(backup+'.absent')==sha(absent_backup(meta['id'],i,row['path'])))
                d.shell('test ! -e '+backup+'\ntest ! -L '+backup)
            else:
                need(d.digest(backup)==row['before'])
    if not rollback:
        need(d.digest(tx+'/state') == sha(b'committed\n'))
    if meta.get("platform_transition"):
        value=meta["platform_transition"]
        source_retained.capture(sys.modules[__name__],d,work,meta,rollback)
        d.shell(source_platform.stat_guard(sys.modules[__name__],tx+"/backup/"+str(len(meta["rows"])-3),value["before"]))
    tag = 'rollback' if rollback else 'apply'
    marker(work,tag+'-checked',sha(readfile(work/'plan.json')).encode())


def restart(d,work,rollback):
    prev,meta = load_plan(d,work)
    tag = 'rollback' if rollback else 'apply'
    requested = json.loads(readfile(work/(tag+'-requested')))
    need(not (work/(tag+'-reboot')).exists(),'Activation already requested')
    need(d.shell('cat /proc/sys/kernel/random/boot_id')==requested['boot'])
    activation_checks(d,work,meta,rollback)
    facts = basic(d)
    need(facts['model']==prev['profile']['model_id'] and facts['boot']==requested['boot'])
    d.shell('test "$($B cat /sys/class/power_supply/usb/online)" = 1')
    write_new(work/(tag+'-reboot'),canonical(requested))
    d.reboot()
    print('SOURCE_NORMAL_REBOOT_REQUESTED',flush=True)


def finish(d,work,rollback):
    prev,meta=load_plan(d,work)
    tag = 'rollback' if rollback else 'apply'
    requested = json.loads(readfile(work/(tag+'-requested')))
    _,state,tx = paths(meta['id'])
    boot = d.shell('cat /proc/sys/kernel/random/boot_id')
    need(str(uuid.UUID(boot))==boot and boot!=requested['boot'])
    if not rollback:
        header = 'ZXS-R1\n{id}\n{commit}\n{challenge}\n'.format(**meta)+meta['rows'][-1]['after']+'\n'
        receipt = d.files([state+'/result'])[0]
        need(receipt.startswith(header.encode()) and d.digest(state+'/result')==sha(receipt))
        verified_boot = receipt[len(header):].decode('ascii').strip()
        need(str(uuid.UUID(verified_boot))==verified_boot and verified_boot!=meta['boot'])
        need(receipt==(header+verified_boot+'\n').encode())
        if not (work/'result').exists():
            need(verified_boot==boot)
        marker(work,'result',receipt)
    activation_checks(d,work,meta,rollback)
    if meta.get('platform_transition'):
        if rollback:
            need(d.digest(tx+'/state')==sha(b'rolled-back\n'),'Platform rollback has no completed terminal state')
        facts,count = check_prior(d,prev,meta['id'],meta,platform_rollback=rollback)
    else:
        facts,count = check_prior(d,prev,meta['id'],meta)
    need(count==meta['transactions'] and facts['boot']==boot)
    d.shell('''test -n "$($B pidof HgrmMediaPlayerApp)"
pid=$($B cat /tmp/zx300-launcher.pid)
test "$($B readlink /proc/$pid/exe)" = /system/vendor/rockbox-zx300/launcher
test "$($B sha256sum /proc/$pid/exe | $B cut -d " " -f1)" = '''+meta['rows'][3]['before' if rollback else 'after'])
    history=sha(d.raw('TX=/none\n'+HISTORY_NATIVE))
    proof=dict(phase='rolled-back' if rollback else 'verified',id=meta['id'],
               parent=meta['parent'],source_commit=meta['commit'],history=history,
               installed=sha(readfile(work/'plan.json')),system_backup=meta['system_backup'])
    marker(work,tag+'-verified.json',canonical(proof))
    inventory=set(predecessor_files(prev,meta))
    if not rollback:
        inventory.update(row['path'] for row in meta['rows'])
    print('SOURCE_FINAL',proof['phase'],'checked',len(inventory),'RX',count,flush=True)
    if not rollback:
        print(d.shell('$B grep -E "^(ZRAM_BOOT|VAR_SWAP) " /data/rockbox-zx300/launcher.log || true\n$B cat /proc/swaps'))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['prepare','apply','resume-staged','restart','verify','rollback','restart-old','verify-old'])
    ap.add_argument('--adb',type=Path,required=True)
    ap.add_argument('--work',type=Path,required=True)
    ap.add_argument('--build',type=Path)
    ap.add_argument('--commit')
    parent=ap.add_mutually_exclusive_group()
    parent.add_argument('--after-rollback',type=Path)
    parent.add_argument('--after-verified',type=Path)
    parent.add_argument('--repair-after-lateboot',type=Path,help='Explicit schema 2 entry-only repair from a separately observed failed-stability parent')
    ap.add_argument('--after-interrupted',type=Path,
                    help='Link one pending-only pre-write interruption on a past boot; requires --after-verified')
    ap.add_argument('--after-restore',type=Path,
                    help='Use one independently verified four-file restoration; requires --after-verified')
    ap.add_argument('--with-pan',action='store_true',help='Also replace the two PAN clients on a verified source installation')
    ap.add_argument('--with-catalog',action='store_true',help='Explicit experiment: install both Sony catalog helpers with the matching launcher and UI')
    ap.add_argument('--with-platform-repair',action='store_true')
    ap.add_argument('--skip-system-backup',action='store_true')
    args=ap.parse_args()
    if args.with_platform_repair and (args.action!='prepare' or not args.repair_after_lateboot):
        ap.error('--with-platform-repair requires prepare --repair-after-lateboot')
    if args.repair_after_lateboot and (args.action!='prepare' or args.with_pan or args.with_catalog or args.after_restore or args.after_interrupted):
        ap.error('--repair-after-lateboot requires prepare with the existing entry layout only')
    if args.after_restore and (args.action!='prepare' or not args.after_verified or args.after_interrupted):
        ap.error('--after-restore requires prepare --after-verified without --after-interrupted')
    if args.after_interrupted and (args.action!='prepare' or not args.after_verified or args.with_pan):
        ap.error('--after-interrupted requires prepare --after-verified without --with-pan')
    if args.with_pan and (args.action!='prepare' or not args.after_verified):
        ap.error('--with-pan is only valid for prepare with --after-verified')
    if args.with_catalog and (args.action!='prepare' or not args.after_verified or args.with_pan or args.after_interrupted):
        ap.error('--with-catalog requires prepare --after-verified without PAN or interrupted migration')
    d=unique(args.adb.absolute())
    work=args.work.resolve()
    if args.action=='prepare':
        need(args.build and args.commit and args.skip_system_backup,'Explicit backup policy required')
        prepare(d,work,args.build.resolve(),args.commit,args.after_rollback,
                args.after_verified.resolve() if args.after_verified else None,with_pan=args.with_pan,
                interrupted=args.after_interrupted.absolute() if args.after_interrupted else None,
                with_catalog=args.with_catalog,
                after_restore=args.after_restore.resolve() if args.after_restore else None,
                repair_after=args.repair_after_lateboot.absolute() if args.repair_after_lateboot else None,
                with_platform=args.with_platform_repair)
    elif args.action=='resume-staged':
        resume_staged(d,work)
    elif args.action in ('apply','rollback'):
        migrate(d,work,args.action=='rollback')
    elif args.action.startswith('restart'):
        restart(d,work,args.action=='restart-old')
    else:
        finish(d,work,args.action=='verify-old')


if __name__=='__main__':
    main()
