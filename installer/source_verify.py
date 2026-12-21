"""Generate the normal-boot verifier for one source upgrade from portable 1.3.

The caller admits the predecessor with installed_source before staging. The
private ZXS1 record pins the final inventory after this script is hashed.
No portable request, receipt, acknowledgement or backup is ever written here.
"""
from hashlib import sha256
import re
import uuid

BASE = 'system/vendor/rockbox-zx300/'
PATHS = tuple(BASE + name for name in (
    'network/cloud-music', 'network/cloud-player', 'sony-cloud-body.js',
    'launcher', 'firmware-verify.sh', 'firmware-checksums.sha256'))
PAN_CLIENTS = (BASE + 'network/client', BASE + 'network/client-audio')
PAN_PATHS = PATHS[:-2] + PAN_CLIENTS + PATHS[-2:]
# Archive order is immutable. New plans replace the dispatch script in the
# same transaction as its companion JS, preserving the old one for rollback.
ENTRY = BASE + 'sony-cloud-entry.sh'
ENTRY_PATHS = PATHS[:-2] + (ENTRY,) + PATHS[-2:]
ENTRY_PAN_PATHS = PAN_PATHS[:-2] + (ENTRY,) + PATHS[-2:]
CATALOG_HELPERS = tuple(BASE + 'network/' + name for name in
                        ('sony-stream-catalog-reader', 'sony-catalog-indexer'))
# Explicit experiment only. Keep old archive indices and generated scripts intact.
ENTRY_CATALOG_PATHS = ENTRY_PATHS[:-2] + CATALOG_HELPERS + ENTRY_PATHS[-2:]
PLATFORM='system/vendor/sony/plugins/platforms/libqeglfs.so'
PLATFORM_PATHS=ENTRY_PATHS[:-2]+(PLATFORM,)+ENTRY_PATHS[-2:]
LAYOUTS = (PATHS, PAN_PATHS, ENTRY_PATHS, ENTRY_PAN_PATHS, ENTRY_CATALOG_PATHS, PLATFORM_PATHS)


def row_paths(rows):
    """Backup indices belong to the transaction that created them."""
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError('Invalid source rows')
    names = tuple(row.get('path') for row in rows)
    if names not in LAYOUTS:
        raise ValueError('Unexpected source replacement paths or backup order')
    return names


def _hex(value, size=64):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{%d}' % size, value):
        raise ValueError('Invalid source verification identity')
    return value


def _proof(*fields):
    return sha256(('\n'.join(fields) + '\n').encode('ascii')).hexdigest()


def absent_backup(ident, index, path):
    """Immutable evidence that this transaction did not replace an old file."""
    _hex(ident, 16)
    if (type(index) is not int or path not in CATALOG_HELPERS or
            ENTRY_CATALOG_PATHS.index(path) != index):
        raise ValueError('Unexpected absent source backup')
    return ('ZXS-ABSENT1\n%s\n%d\n%s\n' % (ident, index, path)).encode('ascii')


def generate(ident, commit, previous, paths, boot_before, challenge, sources=(), *, restores=(), platform=None):
    """Return ASCII shell code. The predecessor must be verified before use."""
    _hex(ident, 16)
    _hex(commit, 40)
    _hex(challenge)
    if not isinstance(paths, (tuple, list)) or tuple(paths) not in LAYOUTS:
        raise ValueError('Unexpected source replacement paths or backup order')
    paths = tuple(paths)
    if paths in (PAN_PATHS, ENTRY_PAN_PATHS) and not sources:
        raise ValueError('PAN requires a verified source predecessor')
    if paths == ENTRY_CATALOG_PATHS and not sources:
        raise ValueError('Catalog experiment requires a verified source predecessor')
    if not isinstance(boot_before, str) or not re.fullmatch(
            '[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', boot_before) or not uuid.UUID(boot_before).int:
        raise ValueError('Expected a canonical boot UUID')
    from portable_upgrade import verify_previous
    previous = verify_previous(previous)
    prior = previous['prior']
    import source_platform as platform_api
    import source_retained as retained_api
    import source_upgrade as upgrade_api
    interfaces=platform_api.inherited(upgrade_api,previous,sources)
    if platform is not None:
        platform_api.descriptor(upgrade_api,previous,platform)
        if interfaces or paths!=PLATFORM_PATHS or platform["id"]!=ident or platform["source_commit"]!=commit:
            raise ValueError("Unexpected current platform transition")
    elif paths==PLATFORM_PATHS:raise ValueError("Missing current platform transition")
    profile = previous['profile']
    if (previous['version'] != '1.3.0' or prior['id'] == ident or
            prior['nonce'] == challenge or
            not (set(paths) - set(CATALOG_HELPERS) - ({PLATFORM} if platform else set())) <= previous['files'].keys()):
        raise ValueError('Expected a distinct upgrade from portable 1.3')
    old = prior['id']
    boot = profile['normal']['/emmc@bootimg']
    result = _proof('RXR1', old, prior['nonce'], 'verified', prior['manifest'])
    proofs = {
        '$PRIVATE/pending': _proof('RXP1', old, prior['nonce'], prior['manifest'], prior['checks']),
        '$PRIVATE/boot.sha256': _proof(boot),
        '$PRIVATE/backups.sha256': prior['backups'],
        '$OLD/request.txt': _proof('RX1', old, prior['nonce'], prior['policy'],
                                   profile['usb_serial_sha256'], prior['upg']),
        '$OLD/result.txt': result,
        '$OLD/host-confirmed.txt': result,
        '$OLD/state': _proof('committed'),
        '$OLD/system-backup-policy': _proof(prior['policy']),
        '$TX/state': _proof('committed'),
    }
    # The verifier and table are always last. Carry hashes by path,
    # but always check each transaction's original backup numbering.
    before = {path: previous['files'][path]['sha256']
              for path in (*ENTRY_PAN_PATHS, *CATALOG_HELPERS) if path in previous['files']}
    if interfaces or platform:
        before[PLATFORM]=(interfaces[0] if interfaces else platform)["before"]["sha256"]
    missing_backups = []
    seen = {ident, old}
    for link in sources:
        source = _hex(link['id'], 16)
        names = row_paths(link['rows'])
        if source in seen or not (set(names) - set(CATALOG_HELPERS)) <= before.keys():
            raise ValueError('Unexpected source predecessor')
        seen.add(source)
        state = '/data/zx300-remix-source-' + source
        tx = '/' + BASE + 'source-' + source
        proofs[state + '/pending'] = _hex(link['pending'])
        proofs[state + '/result'] = _hex(link['result'])
        proofs[tx + '/state'] = _proof('committed')
        proofs[tx + '/engine-id'] = _hex(link['engine'])
        for index, row in enumerate(link['rows']):
            path = row['path']
            if row['before'] != before.get(path):
                raise ValueError('Discontinuous source inventory')
            if row['before'] is None:
                if (names != ENTRY_CATALOG_PATHS or type(row.get('before_mode')) is not int or
                        row['before_mode'] != 0 or type(row.get('before_size')) is not int or row['before_size'] != 0):
                    raise ValueError('Invalid absent predecessor')
                proofs[tx + '/backup/%d.absent' % index] = sha256(absent_backup(source,index,path)).hexdigest()
                missing_backups.append(tx + '/backup/%d' % index)
            else:
                proofs[tx + '/backup/%d' % index] = before[path]
            before[path] = _hex(row['after'])
    additions = [PLATFORM] if platform else []
    for index, path in enumerate(paths):
        if path in before:
            proofs['$TX/backup/%d' % index] = before[path]
        else:
            if paths != ENTRY_CATALOG_PATHS:
                raise ValueError('Missing source predecessor')
            proofs['$TX/backup/%d.absent' % index] = sha256(absent_backup(ident,index,path)).hexdigest()
            missing_backups.append('$TX/backup/%d' % index)
            additions.append(path)
    values = {
        'ID': ident, 'COMMIT': commit, 'CHALLENGE': challenge, 'OLD': old,
        'BOOT': boot, 'BEFORE': boot_before, 'MODEL': profile['model_id'],
        'PROOFS': '\n'.join('check "%s" %s' % pair for pair in proofs.items()),
        'CHANGES': '\n'.join('    changed["/%s"]=1' % path for path in paths[:-1]),
        'TABLE': str(len(paths) - 1),
    }
    if restores:
        import source_reconcile
        source_reconcile.linked(dict(id=ident,sources=list(sources),restores=list(restores)))
        values['PROOFS'] += '\n'+'\n'.join(source_reconcile.checks(restores))
    script = _SCRIPT
    if interfaces or platform:
        view=platform_api.normal(upgrade_api,previous,sources)
        if platform:view["/"+PLATFORM]=platform["after"]["sha256"]
        values["PROOFS"] += "\n"+"\n".join(upgrade_api.hash_guard(path,digest) for path,digest in sorted(view.items()))
        effective=platform or interfaces[-1]
        # Runtime inode identity is unknown at build time, so validate
        # the fixed witness and both real pairs before the normal receipt.
        if platform:
            values["PROOFS"] += "\n"+retained_api.verifier_definitions(ident,effective)+"\nri_after"
        else:
            for link in sources:
                if link.get("platform_transition"):
                    values["PROOFS"] += "\n"+retained_api.committed_guard(upgrade_api,link["platform_transition"],link["id"],link["rows"],link["pending"],link["platform_inodes"])
        values["PROOFS"] += "\n# PLATFORM-TRANSITION "+upgrade_api.sha(upgrade_api.canonical(effective))
        for link in sources:
            if link.get("platform_transition"):
                backup="/"+BASE+"source-"+link["id"]+"/backup/"+str(len(link["rows"])-3)
                values["PROOFS"] += "\n"+platform_api.stat_guard(upgrade_api,backup,link["platform_transition"]["before"])
        if platform:values["PROOFS"] += "\n"+platform_api.stat_guard(upgrade_api,"/"+BASE+"source-"+ident+"/backup/"+str(len(paths)-3),platform["before"])
    if paths == ENTRY_CATALOG_PATHS or missing_backups or platform:
        values['PROOFS'] += ''.join('\ntest ! -e "%s" && test ! -L "%s"' % (p,p)
                                    for p in missing_backups)
        values['ADDITIONS'] = '\n'.join('    added["/%s"]=1' % path for path in additions)
        script = script.replace(_TABLE, _CATALOG_TABLE)
    return re.sub('@([A-Z]+)@', lambda m: values[m[1]], script).encode('ascii')


_SCRIPT = r'''#!/bin/sh
set -eu
umask 077
B=/system/xbin/busybox
TX=/system/vendor/rockbox-zx300/source-@ID@
STATE=/data/zx300-remix-source-@ID@
CHECKS=/system/vendor/rockbox-zx300/firmware-checksums.sha256
PRIVATE=/data/zx300-remix-native
OLD=/contents/RX@OLD@
directory() { test -d "$1" && test ! -L "$1"; }
regular() { test -f "$1" && test ! -L "$1"; }
digest() {
    sum=$($B sha256sum "$1") || return 1
    $B printf '%s\n' "${sum%% *}"
}
check() { regular "$1" && test "$(digest "$1")" = "$2"; }
new_boot() {
    test "$1" != "@BEFORE@" && test "$1" != 00000000-0000-0000-0000-000000000000 &&
    test "${#1}" = 36 && $B printf '%s\n' "$1" |
        $B grep -Eq '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
}
ready() {
    $B grep -Eq '^/emmc@contents /contents vfat rw,' /proc/mounts || return 1
    regular /tmp/zx300-launcher.pid || return 1
    read -r pid < /tmp/zx300-launcher.pid || return 1
    case "$pid" in ''|0|*[!0-9]*) return 1;; esac
    test "$($B readlink /proc/"$pid"/exe)" = /system/vendor/rockbox-zx300/launcher &&
        $B pidof HgrmMediaPlayerApp >/dev/null
}
stable() {
    test "$(/bin/nvpflag -x fup)" = 0xFFFFFFFF
    test "$(/bin/nvpflag -x fur)" = 0x4C504D43
    test "$($B awk '$2=="/system"{n++; if($1=="/emmc@android" && $3=="ext4" && $4 ~ /(^|,)ro(,|$)/) ro++} END{print n ":" ro}' /proc/mounts)" = 1:1
}
test "$($B id -u)" = 0
$B grep -Eq '(^| )icx_pm_helper[.]icx_modelid=@MODEL@( |$)' /proc/cmdline
now=$($B cat /proc/sys/kernel/random/boot_id)
new_boot "$now"
stable
for dir in "$STATE" "$TX" "$TX/backup" "$PRIVATE"; do directory "$dir"; done
regular "$CHECKS"
regular "$STATE/pending"
checks=$(digest "$CHECKS")
$B printf 'ZXS1\n@ID@\n@COMMIT@\n@CHALLENGE@\n%s\n' "$checks" | $B cmp - "$STATE/pending"
n=0
until ready; do
    n=$((n+1))
    test "$n" -lt 60
    $B sleep 1
done
directory "$OLD"
directory "$OLD/backup"
@PROOFS@
test "$(digest /emmc@bootimg)" = @BOOT@
# The previous table is pinned by the verified RX record. Retain its exact
# path set and all untouched hashes. Compare one line at a time on the player.
$B awk -v old="$TX/backup/@TABLE@" '
BEGIN {
@CHANGES@
}
{
    if ((getline prior < old) != 1 || length($1)!=64 || $1 ~ /[^0-9a-f]/ ||
        substr(prior,65)!=substr($0,65) || (!($2 in changed) && prior!=$0)) exit 41
    if ($2=="/system/vendor/rockbox-zx300/firmware-verify.sh") verifier=1
}
END { if (!verifier || (getline prior < old)!=0) exit 42 }
' "$CHECKS"
for list in "$PRIVATE/backups.sha256" "$CHECKS"; do
    while read -r hash path; do regular "$path"; done < "$list"
    $B sha256sum -c "$list" >/dev/null
done
stable
ready
receipt() { $B printf 'ZXS-R1\n@ID@\n@COMMIT@\n@CHALLENGE@\n%s\n%s\n' "$checks" "$1"; }
test ! -L "$STATE/result"
if test -e "$STATE/result"; then
    regular "$STATE/result"
    first=$($B tail -n 1 "$STATE/result")
    new_boot "$first"
    receipt "$first" | $B cmp - "$STATE/result"
    exit 0
fi
# Link a completed record without replacing an existing result, even if the
# wrapper happened to start twice. Never reuse an interrupted temporary file.
part="$STATE/result.part.$now.$$"
test ! -L "$part"
(set -C; receipt "$now" > "$part")
$B sync
$B ln "$part" "$STATE/result"
$B rm "$part"
$B sync
'''

# New layouts may add only the exact helper paths declared by their plan.
# Retain the legacy template above verbatim so archived plans still regenerate.
_TABLE = _SCRIPT[_SCRIPT.index('$B awk -v old='): _SCRIPT.index('\nfor list in')]
_CATALOG_TABLE = r'''$B awk -v old="$TX/backup/@TABLE@" '
BEGIN {
@CHANGES@
@ADDITIONS@
}
{
    if (NF!=2 || length($1)!=64 || $1 ~ /[^0-9a-f]/ || seen[$2]++) exit 41
    if ($2 in added) { added[$2]++; next }
    if ((getline prior < old) != 1 || substr(prior,65)!=substr($0,65) ||
        (!($2 in changed) && prior!=$0)) exit 41
    if ($2=="/system/vendor/rockbox-zx300/firmware-verify.sh") verifier=1
}
END {
    if (!verifier || (getline prior < old)!=0) exit 42
    for (path in added) if (added[path]!=2) exit 42
}
' "$CHECKS"'''
