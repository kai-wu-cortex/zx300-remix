"""Local read-only collection of a committed source transaction after an extra boot.

This is a separate protocol. It never creates source result/apply-verified files,
never changes finish(), and currently has no installation consumer.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import re
import secrets
import uuid

SCHEMA = 'ZXL-OBS3'
REQUEST = 'ZXL-REQUEST3'
CONTENTS_POLICY = 'vfat:fmask=0000:dmask=0000:uid=0:gid=0'
SYSTEM_GROUP_POLICY = 'packaged-mode-root-owner-stable-untouched-gid-v1'
OLD_FILES = {'new', 'originals', 'build.json', 'pending', 'plan.json', 'apply.sh',
             'apply-requested', 'apply-checked', 'apply-reboot'}
FINAL_FILES = {'request.json', 'original-device-receipt.bin', 'prior-history.bin',
               'snapshot-script.sh', 'capture.bin', 'incident.txt', 'observation.json'}
SONY = '/system/vendor/sony/bin/HgrmMediaPlayerApp'


def need(value, message):
    if not value:
        raise ValueError(message)


def plain(path, directory=False):
    path = Path(path)
    need(path.is_absolute() and path.exists() and not path.is_symlink() and path.resolve() == path,
         'Require a plain absolute local path')
    need(path.is_dir() if directory else path.is_file(), 'Unexpected local path type')
    return path


def read(path):
    return plain(path).read_bytes()


def boot(value):
    need(type(value) is str and str(uuid.UUID(value)) == value and uuid.UUID(value).int, 'Invalid boot UUID')
    return value


def put(path, data):
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
    need(read(path) == data, 'Local evidence writeback mismatch')


def canonical_read(u, path):
    raw = read(path)
    value = json.loads(raw)
    need(u.canonical(value) == raw, 'Noncanonical evidence')
    return value


def safe_path(value):
    need(type(value) is str and re.fullmatch(r'/[-A-Za-z0-9_./+@]+', value) and
         all(part not in ('', '.', '..') for part in value[1:].split('/')), 'Unsafe evidence path')
    return value


@dataclass
class Anchor:
    work: Path
    previous: dict
    meta: dict
    plan: bytes
    receipt: bytes
    prior_history: bytes
    inventory: bytes
    files: dict
    first_boot: str
    engine: bytes


def parse_receipt(u, meta, raw):
    need(type(raw) is bytes, 'Original device receipt bytes required')
    lines = raw.decode('ascii').splitlines()
    need(len(lines) == 6, 'Malformed original receipt')
    first = boot(lines[-1])
    need(first != meta['boot'], 'Receipt cannot use the pre-update boot')
    expected = ('ZXS-R1\n{id}\n{commit}\n{challenge}\n'.format(**meta) +
                meta['rows'][-1]['after'] + '\n' + first + '\n').encode()
    need(raw == expected, 'Original receipt does not match plan')
    return first


def anchor(u, work, previous, receipt, prior_history):
    """Real load_plan recursively verifies all original source/restore archives."""
    work = plain(work, True)
    need({p.name for p in work.iterdir()} == OLD_FILES, 'Preserve final, rollback or unknown old records')
    for name in OLD_FILES - {'new', 'originals'}:
        plain(work / name)
    _, meta = u.load_plan(None, work, previous)
    need(meta['layout'] == 'entry-v1' and meta.get('sources') and not meta.get('interrupted'),
         'First implementation requires existing ordinary rows and an accepted predecessor')
    need(tuple(r['path'] for r in meta['rows']) == u.ENTRY_PATHS and
         all(r['before'] is not None for r in meta['rows']), 'No new files in this observation layout')
    for directory in ('new', 'originals'):
        path = plain(work / directory, True)
        need({p.name for p in path.iterdir()} == {str(i) for i in range(len(meta['rows']))},
             'Unexpected old artifact or backup')
        for file in path.iterdir(): plain(file)
    plan = read(work / 'plan.json')
    need(u.canonical(meta) == plan and read(work / 'apply-checked') == u.sha(plan).encode(), 'Wrong checked plan')
    prior_hash = u.source_history(prior_history, previous['profile']['history_sha256'],
        meta.get('sources', []), meta.get('retained'), meta.get('interrupted'), u.source_reconcile.linked(meta))
    guards = u.identity(previous, meta['id'], False, prior_hash, meta['sources'],
                        meta.get('interrupted'), u.source_reconcile.linked(meta))
    guards += '\ntest "$($B cat /proc/sys/kernel/random/boot_id)" = ' + boot(meta['boot'])
    engine = u.source_engine.generate(meta['id'], meta['rows'], guards, meta['pending'])
    need(read(work / 'apply.sh') == engine, 'Original apply engine cannot be reproduced')
    request = u.canonical(dict(boot=meta['boot'], engine=u.sha(engine)))
    need(read(work / 'apply-requested') == request == read(work / 'apply-reboot'), 'Original activation changed')
    first = parse_receipt(u, meta, receipt)
    files = dict(u.predecessor_files(previous, meta))
    for row in meta['rows']:
        files[row['path']] = dict(files[row['path']], sha256=row['after'], size=row['size'], mode=row['mode'])
    inventory = read(work / 'new' / str(len(meta['rows']) - 1))
    need(u.source_reconcile.table(inventory) == {p: r['sha256'] for p, r in files.items() if p != u.CHECKS}
         and u.sha(inventory) == files[u.CHECKS]['sha256'], 'Complete inventory differs from accepted chain')
    for path, row in files.items():
        safe_path('/' + path)
        need(type(row['size']) is int and row['size'] >= 0 and type(row['mode']) is int and
             row['mode'] in (0o600, 0o644, 0o755), 'Unsupported expected file metadata')
        need(row['size'] != 0 or row['sha256'] == u.sha(b''), 'Zero-sized entry must have the empty content digest')
        if path.startswith('contents/'):
            need(row['mode'] in (0o644,0o755), 'Unexpected packaged contents mode')
    return Anchor(work, previous, meta, plan, receipt, prior_history, inventory, files, first, engine)


def folders(u, a):
    links = a.meta.get('sources', []) + [a.meta]
    if a.meta.get('retained'): links.append(a.meta['retained'])
    sources = {p for link in links for p in u.paths(link['id'])[1:]}
    for link in links:
        if link.get('interrupted'): sources.add(u.paths(link['interrupted']['id'])[1])
    restores = {p for link in u.source_reconcile.linked(a.meta) for p in u.source_reconcile.paths(link['id'])[1:]}
    return sources, restores


def folder_guard(kind, expected):
    for value in expected: safe_path(value)
    # Do not hide a failed type test in a pipeline whose final sort succeeds.
    choices='|'.join(sorted(expected)) or '/no-permitted-transaction-directory'
    lines=['for x in /system/vendor/rockbox-zx300/' + kind + '-* /data/zx300-remix-' + kind + '-*; do',
           'if test -e "$x" || test -L "$x"; then', 'test -d "$x"', 'test ! -L "$x"',
           'case "$x" in '+choices+') ;; *) exit 47;; esac', 'fi', 'done']
    for value in sorted(expected): lines += ['test -d '+value, 'test ! -L '+value]
    return '\n'.join(lines)


def runtime_mode(path, row):
    # vfat does not store per-file POSIX mode. The snapshot separately proves
    # the exact mount projection; the original package mode is still validated.
    return 0o777 if path.startswith('contents/') else row['mode']


def runtime_gid(a, path):
    rewritten={r['path'] for source in a.meta.get('sources',[])+[a.meta] for r in source['rows']}
    if path.startswith('contents/') or path in rewritten:
        return 0
    # The authentic package has no gid field. Untouched read-only resources
    # have no group-write bit and may legitimately remain in Android gid2000.
    need(path.startswith('system/') and a.files[path]['mode'] & 0o022 == 0,
         'Unknown permission model for an untouched resource')
    return None


CONTENTS_GUARD = r'''contents_options=$($B awk '$1=="/emmc@contents" && $2=="/contents" && $3=="vfat" {n++; o=$4} END {if(n!=1)exit 1; print o}' /proc/mounts)
$B printf '%s\n' "$contents_options" | $B awk -F, '
{ for(i=1;i<=NF;i++) {
 if($i=="rw")rw++;
 if($i=="ro" || $i=="showexec")bad=1;
 split($i,p,"=");
 if(p[1]=="fmask"){f++;if(p[2]!="0000")bad=1}
 if(p[1]=="dmask"){d++;if(p[2]!="0000")bad=1}
 if(p[1]=="uid"){u++;if(p[2]!="0")bad=1}
 if(p[1]=="gid"){g++;if(p[2]!="0")bad=1}
 if(p[1]=="umask"){m++;if(p[2]!="0000")bad=1}
 }} END {if(bad || rw!=1 || f!=1 || d!=1 || u>1 || g>1 || m>1)exit 1}'
'''


PREFIX = r'''set -eu
umask 077
B=/system/xbin/busybox
test "$($B id -u)" = 0
case "${ANDROID_PROPERTY_WORKSPACE:-}" in 6,*|7,*) exit 42;; esac
for fd in 6 7; do test ! -L /proc/self/fd/$fd; done
regular() { test -f "$1" && test ! -L "$1"; }
absent() { test ! -e "$1" && test ! -L "$1"; }
digest() { $B sha256sum "$1" | $B cut -d ' ' -f1; }
regular /contents/.zx300-native-update.lock
test "$($B stat -c %s:%a:%u:%h /contents/.zx300-native-update.lock)" = 0:777:0:1
regular /data/zx300-remix-first.lock
test "$($B stat -c %a:%u:%h /data/zx300-remix-first.lock)" = 600:0:1
native_lock_inode=$($B stat -c %d:%i /contents/.zx300-native-update.lock)
first_lock_inode=$($B stat -c %d:%i /data/zx300-remix-first.lock)
exec 7</contents/.zx300-native-update.lock
test "$($B stat -L -c %d:%i /proc/self/fd/7)" = "$native_lock_inode"
$B flock -n 7
exec 6</data/zx300-remix-first.lock
test "$($B stat -L -c %d:%i /proc/self/fd/6)" = "$first_lock_inode"
$B flock -n 6
lock_guard() {
 regular /contents/.zx300-native-update.lock
 regular /data/zx300-remix-first.lock
 test "$($B stat -c %s:%a:%u:%h /contents/.zx300-native-update.lock)" = 0:777:0:1
 test "$($B stat -c %a:%u:%h /data/zx300-remix-first.lock)" = 600:0:1
 test "$($B stat -c %d:%i /contents/.zx300-native-update.lock)" = "$native_lock_inode"
 test "$($B stat -c %d:%i /data/zx300-remix-first.lock)" = "$first_lock_inode"
 test "$($B stat -L -c %d:%i /proc/self/fd/7)" = "$native_lock_inode"
 test "$($B stat -L -c %d:%i /proc/self/fd/6)" = "$first_lock_inode"
}
lock_guard
item() {
 regular "$2"
 local_stat=$($B stat -c %s:%a:%u:%g:%h "$2")
 case "$local_stat" in "$4:$5:0:"*":1") ;; *) exit 46;; esac
 local_group=$($B printf '%s' "$local_stat" | $B cut -d: -f4)
 case "$local_group" in ''|*[!0-9]*) exit 46;; esac
 if test "$6" != observe; then test "$local_group" = "$6"; fi
 local_hash=$(digest "$2")
 test "$local_hash" = "$3"
 test "$($B stat -c %s:%a:%u:%g:%h "$2")" = "$local_stat"
 $B printf '%s|%s|%s|%s\n' "$1" "$2" "$local_hash" "$local_stat"
}
process() {
 p=$($B pidof "$2")
 case "$p" in ''|0*|*[!0-9]*) exit 46;; esac
 test "$p" -gt 1
 test "$($B readlink /proc/$p/exe)" = "$3"
 stamp=$($B sed 's/^.*) //' /proc/$p/stat | $B awk '{print $20}')
 case "$stamp" in ''|*[!0-9]*) exit 46;; esac
 test "$(digest /proc/$p/exe)" = "$4"
 test "$($B pidof "$2")" = "$p"
 test "$($B sed 's/^.*) //' /proc/$p/stat | $B awk '{print $20}')" = "$stamp"
 $B printf '%s %s %s %s\n' "$1" "$p" "$stamp" "$4"
}
'''


def script(u, a, nonce):
    u.token(nonce, 32)
    ident = a.meta['id']
    _, state, tx = u.paths(ident)
    guards = u.identity(a.previous, ident, True, u.sha(a.prior_history), a.meta['sources'],
                        a.meta.get('interrupted'), u.source_reconcile.linked(a.meta))
    sources, restores = folders(u, a)
    guards += '\n' + folder_guard('source', sources) + '\n' + folder_guard('restore', restores) + '\nlock_guard\n' + CONTENTS_GUARD
    idle = '\n'.join((u.source_engine.PAN_IDLE, u.source_engine.CATALOG_IDLE,
        'for name in cloud-player cloud-music; do rc=0; found=$($B pidof "$name") || rc=$?; '
        'test "$rc" = 1; test -z "$found"; done',
        'absent /tmp/zx300-ui\nabsent /tmp/zx300-sony-dispatch.lock',
        'test -z "$($B cat /sys/class/android_usb/android0/f_mass_storage/lun*/file)"',
        'for n in 0 4; do test "$($B cat /proc/asound/card0/pcm${n}p/sub0/status)" = closed; done',
        'test "$($B wc -l < /proc/swaps)" = 1',
        'regular /data/rockbox-zx300/enabled\ntest "$($B stat -c %a:%u:%h /data/rockbox-zx300/enabled)" = 600:0:1',
        'absent ' + state + '/enabled.saved'))
    current = {'pending': read(a.work/'pending'), 'result': a.receipt, 'state': b'committed\n',
               'engine-id': (u.sha(json.dumps(a.meta['rows'],sort_keys=True).encode())+'\n').encode()}
    body = [PREFIX, 'for sample in 1 2; do', guards, idle,
            "$B printf 'ZXL-BEGIN " + nonce + " %s\\n' \"$sample\"",
            'echo BOOT $($B cat /proc/sys/kernel/random/boot_id)',
            'echo UPTIME $($B cut -d " " -f1 /proc/uptime)',
            'echo CONTENTS-POLICY '+CONTENTS_POLICY,
            'echo SYSTEM-GROUP-POLICY '+SYSTEM_GROUP_POLICY]
    process = ('process LAUNCHER launcher /' + u.PATHS[3] + ' ' + a.meta['rows'][3]['after'] + '\n' +
               'process SONY HgrmMediaPlayerApp ' + SONY + ' ' + a.previous['profile']['normal'][SONY])
    body.append(process)
    for path, row in sorted(a.files.items()):
        group=runtime_gid(a,path)
        body.append('item FILE /%s %s %d %o %s' % (path,row['sha256'],row['size'],runtime_mode(path,row),
                     'observe' if group is None else str(group)))
    for i,row in enumerate(a.meta['rows']):
        body.append('item BACKUP %s/backup/%d %s %d %o 0' % (tx,i,row['before'],row['before_size'],row['before_mode']))
    for name, raw in current.items():
        path = (state if name in ('pending','result') else tx) + '/' + name
        body.append('item TRANSACTION %s %s %d 600 0' % (path,u.sha(raw),len(raw)))
    body += ['echo ENABLED $(digest /data/rockbox-zx300/enabled)',
        'echo RECEIPT-BEGIN', '$B cat ' + state + '/result', 'echo RECEIPT-END',
        'echo HISTORY-BEGIN', '(TX=/none\n' + u.HISTORY_NATIVE + '\n)', 'echo HISTORY-END',
        process.replace('process LAUNCHER ', 'process LAUNCHER-END ').replace('process SONY ', 'process SONY-END '),
        'echo BOOT-END $($B cat /proc/sys/kernel/random/boot_id)',
        'echo UPTIME-END $($B cut -d " " -f1 /proc/uptime)',
        # Full guards are repeated after hashing, not just as preconditions.
        guards, idle, "$B printf 'ZXL-END " + nonce + " %s\\n' \"$sample\"",
        'if test "$sample" = 1; then $B sleep 1; fi', 'done']
    result = ('\n'.join(body) + '\n').encode('ascii')
    need(len(result) <= 1024*1024, 'Bounded observation script exceeded')
    return result


def strip_current(u, a, full):
    _, state, _ = u.paths(a.meta['id'])
    lines = full.splitlines(keepends=True)
    for line in (state+'\n', 'directory\n', a.meta['pending']+'  '+state+'/pending\n',
                 u.sha(a.receipt)+'  '+state+'/result\n'):
        value = line.encode()
        need(value in lines, 'Missing current transaction history')
        lines.remove(value)
    need(b''.join(lines) == a.prior_history, 'Full history differs beyond this exact transaction')


def process_fields(value, expected_hash):
    parts=value.split()
    need(len(parts)==3 and all(re.fullmatch('[0-9]+',x) for x in parts[:2]) and
         int(parts[0])>1 and int(parts[1])>0 and parts[2]==expected_hash, 'Bad live process identity')
    return value


def parse_capture(u, a, raw, nonce):
    need(type(raw) is bytes and len(raw) <= 4*1024*1024 and b'\r' not in raw, 'Invalid capture bytes')
    text=raw.decode('ascii'); rest=text; summaries=[]; previous_end=-1; observed_boot=None; owners=None; enabled=None; groups=None
    expected_records={}
    for path,row in a.files.items(): expected_records[('FILE','/'+path)]=(row['sha256'],row['size'],runtime_mode(path,row),runtime_gid(a,path))
    _,state,tx=u.paths(a.meta['id'])
    for i,row in enumerate(a.meta['rows']):expected_records[('BACKUP',tx+'/backup/'+str(i))]=(row['before'],row['before_size'],row['before_mode'],0)
    tx_values={'pending':read(a.work/'pending'),'result':a.receipt,'state':b'committed\n',
        'engine-id':(u.sha(json.dumps(a.meta['rows'],sort_keys=True).encode())+'\n').encode()}
    for name,value in tx_values.items():
        path=(state if name in ('pending','result') else tx)+'/'+name
        expected_records[('TRANSACTION',path)]=(u.sha(value),len(value),0o600,0)
    for index in (1,2):
        begin='ZXL-BEGIN %s %d\n'%(nonce,index); end='ZXL-END %s %d\n'%(nonce,index)
        need(rest.startswith(begin) and rest.count(end)==1,'Missing/duplicate capture boundary')
        part,rest=rest[len(begin):].split(end,1)
        need(part.count('RECEIPT-BEGIN\n')==part.count('RECEIPT-END\n')==1 and
             part.count('HISTORY-BEGIN\n')==part.count('HISTORY-END\n')==1,'Bad evidence sections')
        front,remaining=part.split('RECEIPT-BEGIN\n',1)
        receipt,remaining=remaining.split('RECEIPT-END\n',1)
        need(receipt.encode()==a.receipt and remaining.startswith('HISTORY-BEGIN\n'),'Receipt changed during capture')
        history,tail=remaining[len('HISTORY-BEGIN\n'):].split('HISTORY-END\n',1)
        strip_current(u,a,history.encode())
        fields={}; records={}
        for line in (front+tail).splitlines():
            if '|' in line:
                bits=line.split('|');need(len(bits)==4,'Bad file observation')
                key=(bits[0],bits[1]); need(key not in records,'Duplicate observed file')
                match=re.fullmatch(r'([0-9]+):([0-7]+):0:([0-9]+):1',bits[3]);need(match,'Unsafe observed metadata')
                need(int(match[3])<=4294967295,'Invalid observed group ID')
                u.token(bits[2]);records[key]=(bits[2],int(match[1]),int(match[2],8),int(match[3]))
            else:
                key,sep,value=line.partition(' ');need(sep and key not in fields,'Unknown/duplicate capture field')
                fields[key]=value
        need(set(fields)=={'BOOT','BOOT-END','UPTIME','UPTIME-END','LAUNCHER','LAUNCHER-END','SONY','SONY-END','ENABLED','CONTENTS-POLICY','SYSTEM-GROUP-POLICY'},
             'Missing or foreign observation fields')
        need(fields['CONTENTS-POLICY']==CONTENTS_POLICY,'Unknown runtime permission projection')
        need(fields['SYSTEM-GROUP-POLICY']==SYSTEM_GROUP_POLICY,'Unknown untouched group policy')
        now=boot(fields['BOOT']); need(now==boot(fields['BOOT-END']) and
            now not in (a.meta['boot'],a.first_boot) and (observed_boot is None or observed_boot==now),'Unexpected boot transition')
        observed_boot=now
        for key in ('UPTIME','UPTIME-END'):need(re.fullmatch(r'[0-9]+\.[0-9]{1,3}',fields[key]),'Invalid uptime')
        start,end_time=[round(float(fields[key])*1000) for key in ('UPTIME','UPTIME-END')]
        need(previous_end<=start<=end_time,'Nonmonotonic capture');previous_end=end_time
        current=(process_fields(fields['LAUNCHER'],a.meta['rows'][3]['after']),
                 process_fields(fields['SONY'],a.previous['profile']['normal'][SONY]))
        need(fields['LAUNCHER']==fields['LAUNCHER-END'] and fields['SONY']==fields['SONY-END'] and
             (owners is None or current==owners),'Program lifetime changed')
        owners=current;u.token(fields['ENABLED'])
        need(enabled is None or enabled==fields['ENABLED'],'Enable marker changed');enabled=fields['ENABLED']
        need(set(records)==set(expected_records),'Incomplete or foreign files/backups/transaction')
        for key,expected in expected_records.items():
            actual=records[key]
            need(actual[:3]==expected[:3] and (expected[3] is None or actual[3]==expected[3]),
                 'Mismatched file/backup/transaction metadata')
        current_groups={key:row[3] for key,row in records.items()}
        need(groups is None or current_groups==groups,'Observed file group changed between snapshots')
        groups=current_groups
        summaries.append(dict(index=index,boot=now,uptime_begin_ms=start,uptime_end_ms=end_time,
            file_count=len(a.files),backup_count=len(a.meta['rows']),history_sha256=u.sha(history.encode()),
            capture_sha256=u.sha((begin+part+('ZXL-END %s %d\n'%(nonce,index))).encode())))
    need(not rest,'Trailing capture output')
    return summaries


def request(u,a,nonce,incident):
    u.token(nonce,32);need(type(incident) is bytes and incident and len(incident)<=256*1024,'Filtered incident required')
    return dict(schema=REQUEST,observation_id=nonce,source_folder=a.work.name,source_id=a.meta['id'],
        source_commit=a.meta['commit'],plan=u.sha(a.plan),previous=u.sha(u.canonical(a.previous)),
        engine=u.sha(a.engine),receipt=u.sha(a.receipt),prior_history=u.sha(a.prior_history),
        build=u.sha(read(a.work/'build.json')),request=u.sha(read(a.work/'apply-requested')),
        preapply_boot=a.meta['boot'],receipt_boot=a.first_boot,device_binding=a.previous['profile']['device_sha256'],
        incident=u.sha(incident),contents_runtime_policy=CONTENTS_POLICY,system_group_policy=SYSTEM_GROUP_POLICY,
        purpose='repair-only',stability='failed-observed',
        installation_final_verification_complete=False)


def document(u,a,req,code,raw,summaries):
    return dict(schema=SCHEMA,phase='committed-bytes-observed',purpose='repair-only',
        request_sha256=u.sha(u.canonical(req)),source_id=a.meta['id'],source_commit=a.meta['commit'],
        original_plan=u.sha(a.plan),original_receipt=u.sha(a.receipt),receipt_boot=a.first_boot,
        observed_boot=summaries[0]['boot'],history=summaries[0]['history_sha256'],
        guard_script=u.sha(code),capture=u.sha(raw),snapshots=summaries,contents_runtime_policy=CONTENTS_POLICY,
        system_group_policy=SYSTEM_GROUP_POLICY,
        stability='failed-observed',installation_final_verification_complete=False,
        playback_verified=False,dsee_verified=False,repair_admission_implemented=False)


def verify_archive(u, archive, source, previous):
    archive=plain(archive,True)
    source=plain(source,True)
    need(archive.parent==source.parent and re.fullmatch(r'source-lateboot-[A-Za-z0-9_-]+',archive.name),
         'Observation and original source must remain separate sibling archives')
    need({p.name for p in archive.iterdir()}==FINAL_FILES,'Incomplete or foreign observation archive')
    req=canonical_read(u,archive/'request.json')
    a=anchor(u,source,previous,read(archive/'original-device-receipt.bin'),read(archive/'prior-history.bin'))
    need(u.canonical(req)==u.canonical(request(u,a,req['observation_id'],read(archive/'incident.txt'))),
         'Observation request changed')
    code=script(u,a,req['observation_id']);need(code==read(archive/'snapshot-script.sh'),'Guard script changed')
    raw=read(archive/'capture.bin');summaries=parse_capture(u,a,raw,req['observation_id'])
    expected=document(u,a,req,code,raw,summaries)
    need(read(archive/'observation.json')==u.canonical(expected),'Observation outcome changed')
    return expected


def collect(u,d,source,out,incident):
    """Only original read/check APIs; the caller owns unique-device selection."""
    source=plain(source,True);out=Path(out).absolute()
    plain(out.parent,True)
    need(out.parent==source.parent and out.resolve()==out and not out.exists() and not out.is_symlink()
         and re.fullmatch(r'source-lateboot-[A-Za-z0-9_-]+',out.name),'Use a fresh sibling observation directory')
    previous=u.original(d)
    _,meta=u.load_plan(d,source,previous)
    _,state,_=u.paths(meta['id'])
    receipt=d.files([state+'/result'])[0]
    prior_history=d.raw('TX='+state+'\n'+u.HISTORY_NATIVE)
    a=anchor(u,source,previous,receipt,prior_history)
    facts,count=u.check_prior(d,previous,meta['id'],meta)
    need(count==meta['transactions'] and facts['boot'] not in (meta['boot'],a.first_boot),
         'Not the intended later-boot committed observation')
    nonce=secrets.token_hex(16);req=request(u,a,nonce,incident);code=script(u,a,nonce)
    out.mkdir()
    for name,data in [('request.json',u.canonical(req)),('original-device-receipt.bin',receipt),
        ('prior-history.bin',prior_history),('snapshot-script.sh',code),('incident.txt',incident)]:put(out/name,data)
    try:
        raw=d.raw(code.decode('ascii'),1200)
        put(out/'capture.bin',raw)
        summaries=parse_capture(u,a,raw,nonce)
        need(summaries[0]['boot']==facts['boot'],'Boot changed before locked observations')
        # Re-read the original local archive after collection; never alter it.
        repeated=anchor(u,source,previous,receipt,prior_history)
        need(script(u,repeated,nonce)==code,'Original archive changed during observation')
        result=document(u,a,req,code,raw,summaries)
        put(out/'observation.json',u.canonical(result))
        need(verify_archive(u,out,source,previous)==result,'Independent local replay failed')
        return result
    except Exception as error:
        put(out/'failed.json',u.canonical(dict(schema=SCHEMA,phase='incomplete-observation',
            error_type=type(error).__name__,repair_admission_implemented=False)))
        raise
