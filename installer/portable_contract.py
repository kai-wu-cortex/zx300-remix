"""Public compatibility data and transaction checks for the Sony-window installer.

No per-player fields belong here. A restoration must be independently linked on
the PC, in normal boot, and again in the recovery environment.
"""
import hashlib
import json
import re
from pathlib import Path
from first_install import archive
from first_install.layout import HASHES
from restore_evidence import BOOT, SYSTEM, OFFICIAL
from native_recovery import HISTORY_NATIVE
from remix_release import evidence, transition

TARGET = '1.0.0'
BUNDLE = '57d9e923c80d4e254ffcc8f17d94aaba91df2e7c4fd216e905c4d6dbc7f8fbf9'
INVENTORY = 'e197a996750b9a18aae27ef3c2564ec12bd6f6832780b4d1355b0ffe626b4115'
CHECKS = 'system/vendor/rockbox-zx300/firmware-checksums.sha256'
MODEL = '0x23000004'
MIB = 1024 ** 2
STOCK = {
    '/system/vendor/sony/plugins/platforms/libqeglfs.so': '3940ef4396467148d5f10f9ae6ae083e1d77d3d66c568ef9bb52cb94878a08f7',
    '/system/vendor/sony/bin/HgrmMediaPlayerApp': 'b3809b0ed65abe9060fa9f661eeae3b8460efca1bd108427b9aec32a64d5f0a4',
    '/system/vendor/sony/bin/HgrmMediaPlayerApp.appcfg': '3f22a287fa0291cb1dd3373fe166db80032a23b9af66ab446259698fc279cdef',
    '/system/vendor/sony/lib/libSoundServiceFw.so': '0ad23b67b38b6766c846485d3783650405ab87c6704a1af2951dc04d707d6bfc',
    '/system/vendor/sony/lib/libBtMw.so': '4d07f1c1080135253be96868a25ae7e6ae7694d73999a0a424d45f8081e1ef2e',
    '/system/bin/fwpchk': '5941c98b8699ae59629157d75234d2995b1b6912581ca7e4ef4d43644a0da8b8',
    '/system/bin/nvpflag': '1adb53c9beaa0336c2a9331a74dc5e2e4ec9c1efa7f0c56d6cee2640ddb2d3ab',
    '/system/bin/nvpstr': '00257a00b18b61921a10cf5961736195dfea870f07a290a698eb3ae7f8d23a22',
}
RECOVERY = {
    '/bin/fwpchk': '0732b8a820b15f9cf03736fe0b63d486d06db5bee0b7c328516b28d9c5a5f622',
    '/bin/nvpflag': '921c3db7161eee23d3231b86e7290d42b4e472b85377d3806450585d5a8f9612',
    '/bin/nvpstr': '50d58962a60af25243ab09e63bd3dccfd194cc5a285200550e7d26055fe058df',
    '/emmc@recovery': 'e14d9c451cf216eff334aa200f9ac3903a789e8d20f57a520c2dfdb4a334a3fc',
    '/install_update_script/icx_start_update.sh': 'c7dc43718835b16d2e309b9800375ec29218702f57a78ac3ea7f47a556cb0cd3',
    '/xbin/busybox': '4c21e10a81a05827d4c9c503b4617c325db616fc031160c8b5b0e9d33994c808',
}
BUSYBOX = '662be9356f538c6acb8152cd4fa98f5283bff1517d9a0507c38fda74c7632750'
APP = '/system/vendor/sony/bin/HgrmMediaPlayerApp.appcfg'
LOCK = r'''test ! -L /proc/self/fd/7
case "$ANDROID_PROPERTY_WORKSPACE" in 7,*) exit 91;; esac
test -f /contents/.zx300-native-update.lock
test ! -L /contents/.zx300-native-update.lock
test "$($B stat -c %s /contents/.zx300-native-update.lock)" = 0
exec 7</contents/.zx300-native-update.lock
$B flock -n 7'''.replace('$ANDROID_PROPERTY_WORKSPACE', '$'+'{ANDROID_PROPERTY_WORKSPACE:-}')


def need(value, message='设备或事务校验未通过'):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def token(value, size=64):
    need(isinstance(value, str) and re.fullmatch('[0-9a-f]{%d}' % size, value))
    return value


def inspect_bundle(path):
    need(archive.file_sha(path) == BUNDLE, '应用包校验失败')
    m = archive.inspect(path)
    need(m['version'] == TARGET and sha(canonical(m['files'])) == INVENTORY)
    return m


def normal(boot):
    return {**{k:v for k,v in STOCK.items() if k != APP}, **HASHES,
            '/system/xbin/busybox': BUSYBOX, '/emmc@bootimg': token(boot)}


def restored_paths(record):
    j, p = record['journal'], record['profile']
    need(p['model_id'] == MODEL and p['recovery'] == RECOVERY and
         p['normal'] == normal(j['boot_backup_sha256']))
    need(j['official_upg'] == OFFICIAL and j['phase'] == 'stock-verified')
    need(re.fullmatch('[0-9a-f]{16,32}', j['id']))
    root = '/contents/ZX300-RESTORE-'+j['id']
    need(root == j['remote'] and j['history_sha256'] == p['history_sha256'] == record['history_sha256'])
    prior = p['release']['prior']
    need(transition(p) and prior['id'] == j['prior'] and prior['upg'] == j['prior_upg'])
    token(p['usb_serial_sha256'])
    files = {root+'/stock-verification.json': record['verification_sha256'],
             root+'/official-restored.UPG': OFFICIAL, root+'/prior-remix.UPG': prior['upg'],
             root+'/activation-requested.json': record['activation_sha256'],
             root+'/prepared.json': record['prepared_sha256'],
             '/data/zx300-remix-first/receipt.json': p['installed_receipt_sha256'],
             '/data/zx300-remix-first/complete': sha(b''),
             '/data/zx300-remix-native/backups.sha256': prior['backups']}
    for name, text in evidence(p).items():
        parent = '/data/zx300-remix-native' if name in ('boot.sha256','pending') else '/contents/RX'+prior['id']
        files[parent+'/'+name] = sha(text.encode('ascii'))
    return {n:token(v) for n,v in files.items()}


def history_command(restore_root, new_tx):
    need(re.fullmatch(r'/contents/ZX300-RESTORE-[0-9a-f]{16,32}', restore_root))
    need(re.fullmatch(r'/contents/ZX300-FIRST-[0-9a-f]{16}', new_tx))
    # The local history was recorded before the restore. Check those two
    # directories individually, preserving every other historical marker.
    return 'TX='+restore_root+'\n'+HISTORY_NATIVE.replace(
        'if test "$d" = "$TX"', 'if test "$d" = '+new_tx+' || test "$d" = "$TX"')


def hash_guard(path, digest):
    need(re.fullmatch(r'/[A-Za-z0-9_./@-]+',path) and '..' not in path)
    return 'test "$($B sha256sum '+path+' | $B cut -d " " -f1)" = '+token(digest)


def restore_guards(record, identity, full):
    files = restored_paths(record)
    tx = '/contents/ZX300-FIRST-'+token(identity,16)
    j = record['journal']
    need(identity != j['prior'] and identity != record['profile']['id'])
    challenge = token(record['challenge'])
    need(record['system_backup'] == ('full' if full else 'explicit-skip'))
    checks = [
        LOCK, 'test "$(/bin/nvpflag -x fup)" = 0x70555766',
        'test "$(/bin/nvpstr ufn)" = NW_WM_FW',
        'test -z "$($B pidof HgrmMediaPlayerApp || true)"',
        'capacity=$($B cat /sys/class/power_supply/battery/capacity)',
        'test "$capacity" -ge 50', 'test "$capacity" -le 100',
        'test "$($B cat /sys/class/block/mmcblk0p19/size)" = 1638400',
        'test "$($B cat /sys/class/block/mmcblk0p8/size)" = 32768',
        'test "$($B cat /sys/class/block/mmcblk0p9/size)" = 32768',
        'test -f "$TX/challenge"', 'test ! -L "$TX/challenge"',
        hash_guard(tx+'/challenge',sha(challenge.encode())),
        hash_guard('/emmc@bootimg',BOOT), hash_guard('/emmc@android',SYSTEM),
        'test ! -e /data/zx300-remix-first/rolled-back',
        'test ! -e /system/vendor/sony/bin/ZX300NativeUI',
        'test ! -e /contents/ZX300_REMIX_DISABLE',
        'test ! -e /contents/RX'+identity, 'test ! -e /contents/ZX300-Remix.request.'+identity,
        'test ! -e /data/zx300-remix-verified-'+j['prior'],
        'test -d /data/rockbox-zx300', 'test -f /data/rockbox-zx300/enabled',
        'test ! -L /data/rockbox-zx300', 'test ! -L /data/zx300-remix-first',
        'test ! -L /data/zx300-remix-native',
    ]
    for path,h in sorted(files.items()):
        checks.extend(['test -f '+path, 'test ! -L '+path, hash_guard(path,h)])
    checks.append('$B sha256sum -c /data/zx300-remix-native/backups.sha256 >/dev/null')
    cmd = history_command(j['remote'],tx)
    checks += ['test "$('+cmd+' | $B sha256sum | $B cut -d " " -f1)" = '+token(record['history_sha256'])]
    return checks
