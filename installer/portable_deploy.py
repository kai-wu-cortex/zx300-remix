"""Application phase after a checked first bootstrap or restored-stock reinstall.

The caller owns the exclusive host lease, boot and recovery admission, and
creates a new request after reconciling earlier transactions. Only a new first
install creates private application state. Neither route initiates a reboot.
"""
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
import tempfile
import zipfile

if __package__:
    from .first_install import archive, layout
    from .first_install.services import stop_wampy_script
else:
    from first_install import archive, layout
    from first_install.services import stop_wampy_script


COMPACT_SHA = 'f252b0d019dfd69dca3d2d6a7a660f1af60996fe8f8ff99259df519e0fe0c5c8'
B = '/system/xbin/busybox'
MIB = 1024 * 1024
BLOCK = 6 * MIB
WAMPY_SIZE = 6282812
CONFIG_MAX = 4096
MARGIN = 32 * MIB
FIRST_RESERVE = 8 * MIB  # Separate named recovery originals and FAT directories.


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _parents(files):
    return sorted({str(p) for n in files for p in PurePosixPath(n).parents if str(p) != '.'})


def space_required(manifest, allocation):
    """Peak /contents budget in bytes from an empty new RX transaction.

    Large entries arrive directly in new/. Grouped tar data is bounded by
    BLOCK, including headers and padding. The /contents subtree is renamed,
    never copied. Include both sets of directories, VFAT long names, two
    originals, transaction metadata and free space for fail-stop recovery.
    The bootstrap and boot image budgets are separate.
    """
    require(type(allocation) is int and 512 <= allocation <= 65536
            and not allocation & (allocation-1), 'Invalid FAT allocation unit')
    files = manifest['files']
    def rounded(size):
        require(type(size) is int and 0 <= size <= 128 * MIB, 'Invalid application file size')
        return (size + allocation - 1) // allocation * allocation
    staged = sum(rounded(f['size']) for f in files.values())
    directory_clusters = (2 * len(_parents(files)) + 32) * allocation
    directory_entries = 2 * sum(32 * (1 + (len(PurePosixPath(n).name)+12)//13) for n in files)
    return (staged + rounded(BLOCK) + rounded(WAMPY_SIZE) + rounded(CONFIG_MAX)
            + directory_clusters + rounded(directory_entries) + 2*MIB + MARGIN)


def _groups(files):
    """Yield (raw, paths). Only regular USTAR members with bounded names."""
    small, used = [], 0
    for name, spec in sorted(files.items()):
        # USTAR adds one header per member, plus a padded data segment.
        size = 512 + ((spec['size'] + 511) // 512) * 512
        if size + tarfile.RECORDSIZE + 1024 > BLOCK:
            yield True, [name]
            continue
        if used + size + tarfile.RECORDSIZE + 1024 > BLOCK:
            yield False, small
            small, used = [], 0
        small.append(name)
        used += size
    if small:
        yield False, small


def _block(z, files, raw, names):
    def member(n):
        data = z.read('payload/' + n)
        require(archive.sha(data) == files[n]['sha256'] and len(data) == files[n]['size'],
                'Payload changed during transfer')
        return data
    if raw:
        return member(names[0])
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w', format=tarfile.USTAR_FORMAT) as t:
        for n in names:
            data = member(n)
            item = tarfile.TarInfo(n)
            item.size = len(data)
            t.addfile(item, io.BytesIO(data))
    require(out.tell() <= BLOCK, 'Transfer block too large')
    return out.getvalue()


def _plan(files, groups):
    require(len(set(n.lower() for n in files)) == len(files), 'Destination collision')
    for name in files:
        require(layout.allowed(name) and not any(p.endswith('.') for p in name.split('/')),
                'Invalid application path')
    rows = [f"{i} {files[n]['sha256']} {files[n]['mode']:o} {n}\n"
            for i, (_, names) in enumerate(groups) for n in names]
    return ''.join(rows).encode('ascii')


def _first_bytes(first, config_sha):
    """Exact schema 2 fields, with no path or shell text supplied by the device."""
    require(type(first) is dict and set(first) == {
        'schema','transaction','model_id','device_sha256','bundle_sha256','backup','originals'
    }, 'Invalid first application receipt')
    from sony_models import model_info
    model_info(first['model_id'])
    tag = first['transaction']
    require(type(first['schema']) is int and first['schema'] == 2
            and isinstance(tag,str) and re.fullmatch('[0-9]{8}-[0-9]{6}-[0-9a-f]{8}',tag)
            and first['backup'] == '/contents/ZX300-Remix-Backups/'+tag
            and isinstance(first['device_sha256'],str)
            and re.fullmatch('[0-9a-f]{64}',first['device_sha256'])
            and first['bundle_sha256'] == COMPACT_SHA
            and first['originals'] == {'wampy':layout.WAMPY_SHA256,'appcfg':config_sha},
            'Unbound first application receipt')
    return json.dumps(first,sort_keys=True,separators=(',',':')).encode('ascii')


def _save_first(work, raw, config_sha):
    directory = work/'first-originals'
    directory.mkdir(mode=0o700)
    sums = []
    for index,(name,digest) in enumerate((('wampy',layout.WAMPY_SHA256),('appcfg',config_sha))):
        original, dest = work/'originals'/str(index), directory/name
        require(not original.is_symlink() and original.is_file(),'Invalid first original')
        with original.open('rb') as src, dest.open('xb') as out:
            shutil.copyfileobj(src,out)
        require(archive.file_sha(dest)==digest,'First original changed')
        sums.append(digest+'  '+name+'\n')
    for name,data in (('originals.sha256',''.join(sums).encode()),('receipt.json',raw)):
        with (directory/name).open('xb') as out:
            out.write(data)
        require((directory/name).read_bytes()==data,'First receipt copy changed')


def _first_steps(first, config_sha):
    digest = archive.sha(_first_bytes(first,config_sha))
    checks = f'''directory /data
 absent /data/zx300-remix-first
 absent /data/zx300-remix-native
 absent /data/rockbox-zx300
 absent /contents/ZX300-Remix-Backups
 check "$TX/first-receipt.json" {digest}
 serial=$($B awk '{{for(i=1;i<=NF;i++) if ($i ~ /^androidboot[.]serialno=/) print substr($i,22)}}' /proc/cmdline)
 test "$($B printf %s "$serial" | $B sha256sum | $B cut -d ' ' -f1)" = {first['device_sha256']}
 test "$($B df -k /data | $B awk 'END{{print $4}}')" -ge 1024'''
    # A separate named copy keeps the schema 2 restore record valid without
    # treating an RX backup directory as a legacy first-install transaction.
    backup = f'''SAVED={first['backup']}
absent /contents/ZX300-Remix-Backups
$B mkdir /contents/ZX300-Remix-Backups
$B mkdir "$SAVED"
$B cp "$TX/backup/0" "$SAVED/wampy"
$B cp "$TX/backup/1" "$SAVED/appcfg"
check "$SAVED/wampy" {layout.WAMPY_SHA256}
check "$SAVED/appcfg" {config_sha}
(cd "$SAVED"; set -C; $B printf '%s\\n' '{layout.WAMPY_SHA256}  wampy' '{config_sha}  appcfg' > originals.sha256; $B sha256sum -c originals.sha256 >/dev/null)
$B sync
'''
    # The two success markers are not created until the actual entry points
    # and the read-only remount have been checked. Never reuse a private tree.
    finish = f'''FIRST=/data/zx300-remix-first
APPDATA=/data/rockbox-zx300
absent "$FIRST"
absent "$APPDATA"
absent /data/zx300-remix-native
check "$TX/first-receipt.json" {digest}
check "$SAVED/wampy" {layout.WAMPY_SHA256}
check "$SAVED/appcfg" {config_sha}
$B mkdir "$FIRST"
$B mkdir "$APPDATA"
$B mkdir "$APPDATA/network"
(set -C; $B printf '%s\\n' "$SAVED" > "$FIRST/backup")
$B cp "$TX/first-receipt.json" "$FIRST/receipt.json"
check "$FIRST/receipt.json" {digest}
(set -C; : > "$FIRST/prepared")
$B dd if=/dev/urandom of="$APPDATA/network/random-seed" bs=64 count=1
regular "$APPDATA/network/random-seed"
test "$($B stat -c %s "$APPDATA/network/random-seed")" = 64
$B chmod 600 "$APPDATA/network/random-seed"
$B sync
(set -C; : > "$APPDATA/enabled")
enabled_created=1
(set -C; : > "$FIRST/complete")
complete_created=1
'''
    # If publishing the commit fails, keep the private originals and preserve
    # only these new markers under non-active names for diagnosis.
    undo = ''' if test "${complete_created:-0}" = 1; then
  absent "$FIRST/complete.interrupted" && $B mv "$FIRST/complete" "$FIRST/complete.interrupted" || rc=94
 fi
 if test "${enabled_created:-0}" = 1; then
  absent "$APPDATA/enabled.interrupted" && $B mv "$APPDATA/enabled" "$APPDATA/enabled.interrupted" || rc=95
 fi
'''
    return checks,backup,finish,undo


def _script(ident, manifest, plan_sha, config_sha, new_config_sha, req_sha, count, *, first=None, model='0x23000004'):
    from sony_models import model_info
    model_info(model)
    require(first is None or first['model_id']==model, 'First receipt model mismatch')
    files = manifest['files']
    # Only the two original entry points may exist in /system. The application
    # directories on FAT may remain as empty trees from a verified restoration.
    prerequisites = [f'check /{layout.WAMPY} {layout.WAMPY_SHA256}',
                     f'check /{layout.APPCFG} {config_sha}',
                     f'absent /{layout.WAMPY}.zx300-original']
    for path, digest in layout.HASHES.items():
        prerequisites.append(f'check {path} {digest}')
    for path, digest in layout.RADIO_MD5.items():
        prerequisites.append(f'test "$($B md5sum {path} | $B cut -d " " -f1)" = {digest}')
    for path in layout.SYSTEM_ROOTS + layout.SYSTEM_FILES:
        prerequisites.append('absent /' + path)
    for path in layout.ORIGINALS:
        prerequisites += ['absent /' + path + '.rx-' + ident + suffix for suffix in ('', '.restore')]
    parents = _parents(files)
    prereq = '\n'.join(prerequisites)
    dirs = ' '.join(parents)
    sys_dirs = ' '.join('/'+n for n in parents if any(n == r or n.startswith(r+'/')
                                                       for r in layout.SYSTEM_ROOTS))
    content_dirs = ' '.join('/'+n for n in parents if n.startswith('contents/'))
    system_need = sum(s['size'] for n,s in files.items() if n.startswith('system/'))
    system_need += WAMPY_SIZE + CONFIG_MAX + 64*MIB
    reserve = 0
    backup = finish = undo = ''
    private = '''directory /data/rockbox-zx300
 regular /data/rockbox-zx300/enabled
 directory /data/rockbox-zx300/network
 regular /data/rockbox-zx300/network/random-seed
 directory /data/zx300-remix-first
 regular /data/zx300-remix-first/complete
 regular /data/zx300-remix-first/receipt.json
 absent /data/zx300-remix-first/rolled-back'''
    if first is not None:
        private,backup,finish,undo = _first_steps(first,config_sha)
        reserve = FIRST_RESERVE
    return f'''#!/system/xbin/busybox sh
set -eu
umask 077
B={B}
TX=/contents/RX{ident}
NEW=$TX/new
PLAN=$TX/deploy.plan
W=/{layout.WAMPY}
C=/{layout.APPCFG}
SUFFIX=.rx-{ident}
regular() {{ test -f "$1" || return 1; test ! -L "$1"; }}
absent() {{ test ! -e "$1" || return 1; test ! -L "$1"; }}
directory() {{ test -d "$1" || return 1; test ! -L "$1"; }}
check() {{
 regular "$1" || return 1
 test "$($B sha256sum "$1" | $B cut -d ' ' -f1)" = "$2"
}}
readonly_system() {{
 test "$($B awk '$2=="/system" && $4 ~ /(^|,)ro(,|$)/ {{n++}} END {{print n+0}}' /proc/mounts)" = 1
}}
idle() {{
 absent /tmp/zx300-ui
 absent /tmp/zx300-wiliwili/active
 for f in /proc/asound/card0/pcm*p/sub0/status; do test "$($B cat "$f")" = closed; done
}}
preflight() {{
 idle
 {prereq}
 test "$($B grep -c '^command: HgrmMediaPlayerApp$' "$C")" = 1
 {private}
 for dir in {dirs}; do
  test ! -L "/$dir"
  if test -e "/$dir"; then directory "/$dir"; fi
 done
 for dir in /{layout.CONTENT_ROOTS[0]} /{layout.CONTENT_ROOTS[1]}; do
  if test -d "$dir"; then
   others=$($B find "$dir" ! -type d)
   test -z "$others"
  fi
 done
 while read -r group hash mode path; do
  if test "/$path" != "$W"; then absent "/$path"; fi
 done < "$PLAN"
 test "$($B df -k /system | $B awk 'END{{print $4}}')" -ge {(system_need+1023)//1024}
}}
state() {{
 absent "$TX/state.next"
 (set -C; $B printf '%s\\n' "$1" > "$TX/state.next")
 $B sync
 $B mv "$TX/state.next" "$TX/state"
 $B sync
}}
test "$($B id -u)" = 0
test "$($B awk '{{for(i=1;i<=NF;i++) if ($i ~ /^icx_pm_helper[.]icx_modelid=/) print $i}}' /proc/cmdline)" = icx_pm_helper.icx_modelid={model}
readonly_system
directory /contents
directory "$TX"
test "$($B awk '$2=="/contents" && $3=="vfat" && $4 ~ /(^|,)rw(,|$)/ {{n++}} END {{print n+0}}' /proc/mounts)" = 1
case ",$(getprop sys.sony.config)," in *,msc,*|*,mass_storage,*) exit 11;; esac
case "${{ANDROID_PROPERTY_WORKSPACE:-}}" in 6,*|7,*) exit 12;; esac
test ! -L /proc/self/fd/7
test ! -L /proc/self/fd/6
regular /contents/.zx300-native-update.lock
test "$($B stat -c %s /contents/.zx300-native-update.lock)" = 0
exec 7</contents/.zx300-native-update.lock
$B flock -n 7
if test -e /data/zx300-remix-first.lock || test -L /data/zx300-remix-first.lock; then
 regular /data/zx300-remix-first.lock
 exec 6</data/zx300-remix-first.lock
 $B flock -n 6
fi
check "$TX/request.txt" {req_sha}
test "$($B sed -n '1p' "$TX/request.txt")" = RX1
test "$($B sed -n '2p' "$TX/request.txt")" = {ident}
regular "$TX/recovery-boot-id"
regular "$TX/system-backup-policy"
check "$PLAN" {plan_sha}
if test "$1" = prepare; then
 absent "$TX/state"
 absent "$TX/backup"
 absent "$NEW"
 preflight
 $B mkdir "$NEW"
 for dir in {dirs}; do $B mkdir "$NEW/$dir"; done
 state staging
 exit 0
fi
directory "$NEW"
regular "$TX/state"
test "$($B cat "$TX/state")" = staging
if test "$1" = block; then
 case "$2" in ''|*[!0-9]*) exit 13;; esac
 test "$2" -lt {count}
 if test "$3" = tar; then
  check "$TX/block-$2.tar" "$4"
  $B tar xf "$TX/block-$2.tar" -C "$NEW"
 fi
 found=0
 while read -r group hash mode path; do
  if test "$group" = "$2"; then check "$NEW/$path" "$hash"; found=1; fi
 done < "$PLAN"
 test "$found" = 1
 if test "$3" = tar; then
  check "$TX/block-$2.tar" "$4"
  $B rm "$TX/block-$2.tar"
 fi
 exit 0
fi
test "$1" = commit
absent "$TX/backup"
preflight
check "$TX/staged.sha256" "$2"
check "$TX/installed.sha256" "$3"
for dir in {dirs}; do directory "$NEW/$dir"; done
(cd "$NEW"; $B sha256sum -c "$TX/staged.sha256" >/dev/null)
test "$($B df -k /contents | $B awk 'END{{print $4}}')" -ge {(MARGIN+WAMPY_SIZE+CONFIG_MAX+reserve+1023)//1024}
{stop_wampy_script()}
idle
$B mkdir "$TX/backup"
$B cp "$W" "$TX/backup/0"
$B cp "$C" "$TX/backup/1"
check "$TX/backup/0" {layout.WAMPY_SHA256}
check "$TX/backup/1" {config_sha}
$B cmp "$W" "$TX/backup/0"
$B cmp "$C" "$TX/backup/1"
{backup}state installing
mounted=0
changed=0
restore_entry() {{
 check "$TX/backup/$2" "$3" || return 1
 absent "$1$SUFFIX.restore" || return 1
 $B cp "$TX/backup/$2" "$1$SUFFIX.restore" || return 1
 $B chmod "$4" "$1$SUFFIX.restore" || return 1
 check "$1$SUFFIX.restore" "$3" || return 1
 $B mv "$1$SUFFIX.restore" "$1" || return 1
 check "$1" "$3"
}}
cleanup() {{
 rc=$?
 trap - EXIT HUP INT TERM
 set +e
 # Never restore entry points after the final state rename succeeded,
 # including the narrow signal window during the subsequent sync.
 if test "$mounted" = 0 && test "$($B cat "$TX/state")" = committed; then exit "$rc"; fi
{undo} if test "$changed" = 1; then
  if test "$mounted" = 0; then $B mount -o remount,rw /system && mounted=1; fi
  restore_entry "$W" 0 {layout.WAMPY_SHA256} 755 || rc=91
  restore_entry "$C" 1 {config_sha} 644 || rc=92
 fi
 $B sync
 if test "$mounted" = 1; then $B mount -o remount,ro /system || rc=93; fi
 exit "$rc"
}}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
volume=$($B stat -c %d "$NEW")
for dir in {content_dirs}; do
 if test ! -d "$dir"; then absent "$dir"; $B mkdir "$dir"; fi
 directory "$dir"
 test "$($B stat -c %d "$dir")" = "$volume"
done
while read -r group hash mode path; do
 case "$path" in contents/*)
  absent "/$path"
  regular "$NEW/$path"
  $B mv "$NEW/$path" "/$path"
  ;;
 esac
done < "$PLAN"
idle
$B mount -o remount,rw /system
mounted=1
for dir in {sys_dirs}; do absent "$dir"; $B mkdir -m 755 "$dir"; done
while read -r group hash mode path; do
 case "$path" in system/*)
  if test "/$path" != "$W"; then
   absent "/$path"
   $B cp "$NEW/$path" "/$path"
   $B chmod "$mode" "/$path"
  fi
  ;;
 esac
done < "$PLAN"
(cd /; $B sha256sum -c "$TX/installed.sha256" >/dev/null)
check "$W" {layout.WAMPY_SHA256}
check "$C" {config_sha}
$B cp "$W" "$W.zx300-original"
$B chmod 755 "$W.zx300-original"
check "$W.zx300-original" {layout.WAMPY_SHA256}
$B sed 's/^command: HgrmMediaPlayerApp$/command: ZX300NativeUI/' "$C" > "$C$SUFFIX"
$B chmod 644 "$C$SUFFIX"
check "$C$SUFFIX" {new_config_sha}
$B cp "$NEW$W" "$W$SUFFIX"
$B chmod 755 "$W$SUFFIX"
check "$W$SUFFIX" {files[layout.WAMPY]['sha256']}
idle
$B sync
changed=1
$B mv "$C$SUFFIX" "$C"
$B mv "$W$SUFFIX" "$W"
check "$C" {new_config_sha}
check "$W" {files[layout.WAMPY]['sha256']}
$B sync
$B mount -o remount,ro /system
mounted=0
readonly_system
{finish}state committed
trap - EXIT HUP INT TERM
echo REMIX_APPLICATION_COMMITTED
'''.encode('ascii')


def _checks(files, skip_wampy=False):
    return ''.join(f"{s['sha256']}  {n}\n" for n,s in sorted(files.items())
                   if not skip_wampy or n != layout.WAMPY).encode('ascii')


def _host_originals(d, work, config_sha):
    original = work / 'originals'
    original.mkdir(mode=0o700)
    for i, (path, digest) in enumerate(((layout.WAMPY, layout.WAMPY_SHA256),
                                       (layout.APPCFG, config_sha))):
        local = original / str(i)
        d.pull('/' + path, local)
        require(local.is_file() and not local.is_symlink() and archive.file_sha(local) == digest,
                'Original backup digest mismatch')
    require((original/'0').stat().st_size == WAMPY_SIZE, 'Incorrect original executable size')
    config = (original/'1').read_bytes()
    old = b'command: HgrmMediaPlayerApp'
    require(len(config) <= CONFIG_MAX and config.split(b'\n').count(old) == 1,
            'Unexpected original Sony launch configuration')
    return archive.sha(b'\n'.join(b'command: ZX300NativeUI' if line == old else line
                                  for line in config.split(b'\n')))


def deploy(d, bundle: Path, work: Path, ident: str, expected_config_sha: str, *, first=None, model='0x23000004'):
    """Deploy into a newly created RX request. Never resume a partial write."""
    from sony_models import model_info
    model_info(model)
    require(first is None or first['model_id']==model, 'First receipt model mismatch')
    require(re.fullmatch('[0-9a-f]{16}', ident)
            and re.fullmatch('[0-9a-f]{64}', expected_config_sha), 'Invalid deployment identity')
    bundle, work = Path(bundle), Path(work)
    require(not bundle.is_symlink() and archive.file_sha(bundle) == COMPACT_SHA,
            'Unknown application build')
    if first is not None:
        raw = _first_bytes(first,expected_config_sha)
        require(first['device_sha256']==d.serial_digest,'First receipt belongs to another device')
    manifest = archive.inspect(bundle)
    require(archive.file_sha(bundle) == COMPACT_SHA, 'Application changed during inspection')
    files = manifest['files']
    groups = list(_groups(files))
    plan = _plan(files, groups)
    tx = '/contents/RX' + ident
    # Before every transfer, ensure this is still the same request and the
    # contents volume is on the player. Never overwrite even a partial file.
    guard = f'''set -eu
B={B}
test -d /contents
test ! -L /contents
test -d {tx}
test ! -L {tx}
test -f {tx}/request.txt
test ! -L {tx}/request.txt
$B grep -Eq ' /contents vfat rw(,| )' /proc/mounts
case ",$(getprop sys.sony.config)," in *,msc,*|*,mass_storage,*) exit 11;; esac
'''
    result = d.shell(guard + f'''test ! -e {tx}/state
test ! -L {tx}/state
test ! -e {tx}/new
test ! -L {tx}/new
test ! -e {tx}/backup
test ! -L {tx}/backup
test ! -L /{layout.WAMPY}
test ! -L /{layout.APPCFG}
test "$($B stat -c %s /{layout.WAMPY})" = {WAMPY_SIZE}
test "$($B stat -c %s /{layout.APPCFG})" -le {CONFIG_MAX}
$B sha256sum {tx}/request.txt | $B cut -d ' ' -f1
$B stat -f -c %S /contents
$B df -k /contents | $B awk 'END{{print $4}}'
''').split()
    require(len(result) == 3 and re.fullmatch('[0-9a-f]{64}', result[0])
            and result[1].isdigit() and result[2].isdigit(), 'Cannot verify device free space')
    request_sha = result[0]
    reserve = FIRST_RESERVE if first is not None else 0
    require(int(result[2])*1024 >= space_required(manifest, int(result[1])) + reserve,
            'Insufficient space for application and recovery materials')
    guard += f'''test "$($B sha256sum {tx}/request.txt | $B cut -d ' ' -f1)" = {request_sha}
'''
    new_config_sha = _host_originals(d, work, expected_config_sha)
    script = _script(ident, manifest, archive.sha(plan), expected_config_sha,
                     new_config_sha, request_sha, len(groups), first=first, model=model)
    staged, installed = _checks(files), _checks(files, True)
    require(len(script)+len(plan)+len(staged)+len(installed) <= 2*MIB,
            'Unexpected transfer journal size')
    script_sha = archive.sha(script)

    def send(local, remote, data):
        with local.open('xb') as out:
            out.write(data)
        d.shell(guard + f'test ! -e {remote}\ntest ! -L {remote}')
        d.push(local, remote)

    def run(args):
        return d.shell(guard + f'''test -f {tx}/deploy.sh
test ! -L {tx}/deploy.sh
test "$($B sha256sum {tx}/deploy.sh | $B cut -d ' ' -f1)" = {script_sha}
$B sh {tx}/deploy.sh {args}
''')

    if first is not None:
        _save_first(work,raw,expected_config_sha)
        send(work/'first-receipt.json',tx+'/first-receipt.json',raw)
    for name, data in (('deploy.plan',plan), ('deploy.sh',script),
                       ('staged.sha256',staged), ('installed.sha256',installed)):
        send(work/name, tx+'/'+name, data)
    run('prepare')
    with tempfile.TemporaryDirectory(dir=work) as tmp, zipfile.ZipFile(bundle) as z:
        for index, (raw, names) in enumerate(groups):
            data = _block(z, files, raw, names)
            name = f'block-{index}.tar'
            remote = tx + ('/new/' + names[0] if raw else '/' + name)
            local = Path(tmp) / name
            send(local, remote, data)
            run(f'block {index} {"raw" if raw else "tar"} {archive.sha(data)}')
            local.unlink()
    require(archive.file_sha(bundle) == COMPACT_SHA, 'Application changed before commit')
    for i, digest in enumerate((layout.WAMPY_SHA256, expected_config_sha)):
        local = work / 'originals' / str(i)
        require(not local.is_symlink() and archive.file_sha(local) == digest,
                'Host backup changed before commit')
    result = run('commit ' + archive.sha(staged) + ' ' + archive.sha(installed))
    require(result.splitlines()[-1:] == ['REMIX_APPLICATION_COMMITTED'],
            'No application commit receipt. Preserve all transaction records.')
    require(d.shell(guard + f'$B cat {tx}/state') == 'committed',
            'Commit state mismatch. Reconcile before continuing.')
    return {'state':'committed', 'files':len(files), 'config_sha256':new_config_sha,
            'originals': [layout.WAMPY_SHA256, expected_config_sha]}
