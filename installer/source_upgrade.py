"""One normal-boot, source-only ADB migration from a verified portable 1.3.

No firmware updater, recovery, boot-partition write, portable receipt change,
or download. The PC archive is private and is never part of the checkout.
"""
import argparse
import json
from pathlib import Path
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
from source_verify import PATHS
import source_verify
import source_engine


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


def link_proof(d,prev,meta):
    link=meta.get('retained')
    baseline=prev['profile']['history_sha256']
    if not link:
        return baseline
    need(link['id']!=meta['id'])
    _,old_state,old_tx=paths(link['id'])
    _,state,_=paths(meta['id'])
    need(d.digest(old_state+'/pending')==link['pending'])
    need(d.digest(old_tx+'/state')==sha(b'rolled-back\n'))
    need(d.digest(old_tx+'/engine-id')==sha((token(link['engine'])+'\n').encode()))
    d.shell('test ! -e '+old_state+'/enabled.saved\ntest ! -L '+old_state+'/enabled.saved\n'
            'test ! -e '+old_state+'/result\ntest ! -L '+old_state+'/result')
    for i,path in enumerate(PATHS):
        need(d.digest(old_tx+'/backup/'+str(i))==prev['files'][path]['sha256'])
    raw=d.raw('TX='+state+'\n'+HISTORY_NATIVE)
    return retained_history(raw,baseline,link)


def admit_before(d,prev,meta):
    if 'retained' not in meta:
        return installed_source(d,prev)
    facts,count=check_prior(d,prev,meta['id'],meta)
    need(d.digest('/'+CHECKS)==prev['prior']['checks'])
    d.shell('cd /\n$B sha256sum -c /'+CHECKS+' >/dev/null',600)
    return dict(facts,transactions=count)


def previous_rollback(d,work):
    prev,meta=load_plan(d,work)
    need('retained' not in meta)
    need(readfile(work/'rollback-checked')==sha(readfile(work/'plan.json')).encode())
    engine=sha(json.dumps(meta['rows'],sort_keys=True).encode())
    return dict(id=meta['id'],pending=meta['pending'],engine=engine,
                plan=sha(readfile(work/'plan.json')))


def identity(previous, ident, rollback=False, history=None):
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
    lines.extend(hash_guard(path, value) for path, value in sorted(p['normal'].items()))
    lines.extend([f'TX=/data/zx300-remix-source-{token(ident,16)}',
                  'actual=$(\n'+HISTORY_NATIVE+' | $B sha256sum | $B cut -d " " -f1\n)',
                  'test "$actual" = '+token(history or p['history_sha256'])])
    if not rollback:
        lines.extend([hash_guard('/'+CHECKS, previous['prior']['checks']),
                      '$B sha256sum -c /'+CHECKS+' >/dev/null'])
    return '\n'.join(lines)


def payload(previous, meta, inputs):
    ident, commit, challenge = meta['id'], meta['commit'], meta['challenge']
    need(len(inputs) == 4 and all(isinstance(b, bytes) and 0 < len(b) < 12*1024**2 for b in inputs))
    for data in (inputs[0], inputs[1], inputs[3]):
        need(data[:6] == b'\x7fELF\x01\x01' and data[18:20] == b'\x28\x00'
             and int.from_bytes(data[36:40], 'little') & 0x400, 'Require ARM hard-float binaries')
    need(b'ZRAM_BOOT' in inputs[3] and b'RUST_LITE_PRESSURE' in inputs[3])
    need(b'ZX300NativeCloud.qml' in inputs[2] and b'visibleArtRows' in inputs[2])
    verifier = source_verify.generate(ident, commit, previous, PATHS, meta['boot'], challenge)
    artifacts = dict(zip(PATHS, [*inputs, verifier]))
    inventory = dict(previous['files'])
    for path, data in artifacts.items():
        inventory[path] = dict(inventory[path], sha256=sha(data), size=len(data))
    checks = ''.join(row['sha256']+'  /'+key+'\n' for key,row in sorted(inventory.items())
                     if key != CHECKS).encode('ascii')
    artifacts[CHECKS] = checks
    pending = f'ZXS1\n{ident}\n{commit}\n{challenge}\n{sha(checks)}\n'.encode('ascii')
    rows = []
    for path in PATHS:
        old, data = previous['files'][path], artifacts[path]
        rows.append(dict(path=path, before=old['sha256'], before_mode=old['mode'],
                         before_size=old['size'], after=sha(data), size=len(data), mode=old['mode']))
    return artifacts, pending, rows


def paths(ident):
    token(ident,16)
    return ('/tmp/zx-source-'+ident, '/data/zx300-remix-source-'+ident,
            '/system/vendor/rockbox-zx300/source-'+ident)


def check_prior(d, previous, ident, meta):
    facts = basic(d)
    p = previous['profile']
    need(p['device_sha256'] == d.serial_digest and facts['model'] == p['model_id'])
    prior, count = audit_rx(d, p['usb_serial_sha256'], p['id'])
    need(prior.pop('boot') == p['normal']['/emmc@bootimg'] and prior == previous['prior'])
    linked=link_proof(d,previous,meta)
    d.shell(identity(previous, ident, rollback=True, history=linked), 600)
    return facts, count


def readfile(path):
    need(path.is_file() and not path.is_symlink())
    return path.read_bytes()


def prepare(d, work, build, commit, retained=None):
    need(not work.exists() and not work.is_symlink(), 'Do not overwrite a source transaction')
    need(ROOT not in work.parents, 'Keep device archives outside the repository')
    need(token(commit,40) == source_head())
    previous = original(d)
    inputs = [readfile(build/Path(n).name) for n in PATHS[:4]]
    proof = json.loads(readfile(build/'build.json'))
    need(proof['source_commit'] == commit)
    for n, data in zip(PATHS,inputs):
        need(proof[Path(n).name] == {'bytes':len(data),'sha256':sha(data)})
    ident = secrets.token_hex(8)
    meta = dict(id=ident, commit=commit, challenge=secrets.token_hex(32),
                parent=sha(canonical(previous)), system_backup='explicit-skip')
    if retained is not None:
        meta['retained']=previous_rollback(d,retained)
    facts=admit_before(d,previous,meta)
    meta['boot']=facts['boot']
    artifacts, pending, rows = payload(previous, meta, inputs)
    meta['rows'] = rows
    meta['pending'] = sha(pending)
    meta['transactions'] = facts['transactions']
    folders=d.shell('for x in /system/vendor/rockbox-zx300/source-* /data/zx300-remix-source-*; do '
                    'if test -e "$x" || test -L "$x"; then test ! -L "$x"; test -d "$x"; echo "$x"; fi; done')
    expected=set(paths(meta['retained']['id'])[1:]) if retained is not None else set()
    need(set(folders.splitlines())==expected, 'Preserve unknown source transactions')
    d.shell(identity(previous,ident,True,link_proof(d,previous,meta)),600)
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
        d.pull('/'+path,dest)
        need(sha(readfile(dest))==row['before'] and dest.stat().st_size==row['before_size'])
        write_new(work/'new'/str(i),artifacts[path])
    write_new(work/'pending',pending)
    write_new(work/'build.json',canonical(proof))
    write_new(work/'plan.json',canonical(meta))
    print('SOURCE_PREPARED',ident,'RX',facts['transactions'],'verified originals',len(rows),flush=True)


def load_plan(d,work):
    prev = original(d)
    meta = json.loads(readfile(work/'plan.json'))
    need(meta['parent']==sha(canonical(prev)) and meta['system_backup']=='explicit-skip')
    inputs = [readfile(work/'new'/str(i)) for i in range(4)]
    assets, pending, rows = payload(prev, meta, inputs)
    need(meta['rows']==rows and readfile(work/'pending')==pending and sha(pending)==meta['pending'])
    for i, row in enumerate(rows):
        need(sha(readfile(work/'originals'/str(i)))==row['before'])
        need(readfile(work/'new'/str(i))==assets[row['path']])
    proof=json.loads(readfile(work/'build.json'))
    need(proof['source_commit']==meta['commit'])
    for path, data in zip(PATHS,inputs):
        need(proof[Path(path).name]=={'bytes':len(data),'sha256':sha(data)})
    return prev, meta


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
    guards=identity(prev,ident,False,link_proof(d,prev,meta))+'\ntest "$($B cat /proc/sys/kernel/random/boot_id)" = '+meta['boot']
    code=source_engine.generate(ident,meta['rows'],guards,meta['pending'])
    need(code==readfile(work/'apply.sh') and sha(code)==requested['engine'])
    need(d.digest(stage+'/engine.sh')==sha(code))
    for row in meta['rows']:
        need(d.digest(stage+'/new/'+row['path'])==row['after'])
        need(d.digest('/'+row['path'])==row['before'])
    facts,count=check_prior(d,prev,ident,meta)
    need(count==meta['transactions'] and facts['boot']==meta['boot'])
    print('SOURCE_RESUME_CHECKED',ident,flush=True)
    result=run_engine(d,stage,code)
    need(result.endswith('SOURCE_COMMITTED'))
    print('SOURCE_COMMITTED',flush=True)
    activation_checks(d,work,meta,False)


def migrate(d, work, rollback):
    prev, meta = load_plan(d,work)
    ident = meta['id']
    stage, state, tx = paths(ident)
    pending = meta['pending']
    if rollback:
        need(d.digest(state+'/pending') == pending)
        facts,count = check_prior(d,prev,ident,meta)
        need(count==meta['transactions'])
        stage += '-undo-'+secrets.token_hex(4)
    else:
        need(meta['commit']==source_head())
        facts = admit_before(d,prev,meta)
        need(facts['boot']==meta['boot'] and facts['transactions']==meta['transactions'])
        d.shell('test ! -e '+tx+'\ntest ! -L '+tx)
    if not rollback:
        need(not (work/'apply-requested').exists(), 'Transaction already requested')
    guards = identity(prev,ident,rollback,link_proof(d,prev,meta))
    if not rollback:
        guards += '\ntest "$($B cat /proc/sys/kernel/random/boot_id)" = '+facts['boot']
    code = source_engine.generate(ident,meta['rows'],guards,pending,rollback=rollback)
    tag = 'rollback' if rollback else 'apply'
    script = work/(tag+'.sh')
    marker(work,script.name,code)
    print('SOURCE_CHECKED',tag,'prior-chain',meta['transactions'],flush=True)
    d.shell('umask 077\n$B mkdir '+stage)
    put(d,script,stage+'/engine.sh')
    d.shell('$B sh -n '+stage+'/engine.sh')
    if not rollback:
        d.shell('umask 077\n$B mkdir -p '+stage+'/new/system/vendor/rockbox-zx300/network')
        for i,row in enumerate(meta['rows']):
            put(d,work/'new'/str(i),stage+'/new/'+row['path'])
        d.shell('$B sh -n '+stage+'/new/'+PATHS[4])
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
    need(d.digest(state+'/pending')==meta['pending'])
    d.shell('test -f /data/rockbox-zx300/enabled\ntest ! -e '+state+'/enabled.saved\n'
            '$B grep -Eq "^/emmc@android /system ext4 ro," /proc/mounts\n'
            'cd /\n$B sha256sum -c /'+CHECKS+' >/dev/null',600)
    for i,row in enumerate(meta['rows']):
        need(d.digest('/'+row['path']) == row['before' if rollback else 'after'])
        if not rollback:
            need(d.digest(tx+'/backup/'+str(i))==row['before'])
    if not rollback:
        need(d.digest(tx+'/state') == sha(b'committed\n'))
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
    print('SOURCE_FINAL',proof['phase'],'checked',len(prev['files']),'RX',count,flush=True)
    if not rollback:
        print(d.shell('$B grep "^ZRAM_BOOT " /data/rockbox-zx300/launcher.log || true\n$B cat /proc/swaps'))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['prepare','apply','resume-staged','restart','verify','rollback','restart-old','verify-old'])
    ap.add_argument('--adb',type=Path,required=True)
    ap.add_argument('--work',type=Path,required=True)
    ap.add_argument('--build',type=Path)
    ap.add_argument('--commit')
    ap.add_argument('--after-rollback',type=Path)
    ap.add_argument('--skip-system-backup',action='store_true')
    args=ap.parse_args()
    d=unique(args.adb.absolute())
    work=args.work.resolve()
    if args.action=='prepare':
        need(args.build and args.commit and args.skip_system_backup,'Explicit backup policy required')
        prepare(d,work,args.build.resolve(),args.commit,args.after_rollback)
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
