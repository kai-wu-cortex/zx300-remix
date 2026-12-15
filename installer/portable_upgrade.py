"""Offline construction of a native upgrade for a verified portable installation.

Each public installer contains its target bundle and reviewed source inventories.
Only the user's local transaction gets an identity and a native package. The
caller must compare the independently retained private record against the live
device, receipts, backup bytes and full history before transferring anything.
"""
from copy import deepcopy
import json
from pathlib import Path
import tempfile

import firmware_payload
from first_install import archive, layout
import native_recovery
import portable_contract as contract
from portable_contract import canonical, need, sha, token
from remix_release import transition, version


# Keep prior inventory digests here when shipping a newer target. They are not
# supplied by a player, a saved record or an editable version string.
TRUSTED_SOURCES = {
    '0.5.8': '9fbdadbaa943d4cffbacd326c2e69be87feed377cf2ac74cbea57f107e173ecf',
    '1.0.0': 'e197a996750b9a18aae27ef3c2564ec12bd6f6832780b4d1355b0ffe626b4115',
    '1.1.0': '9c5a59879184247941e28449ba58e043c7cbef0fa999ea407cede3557991bf6d',
    '1.1.1': '58c30f0b99bb3f0b44c50505da4b668820c4a66630d1f685fbf7b106ab302be3',
    '1.2.0': '358aa9e8bf8c5cd7acf62fb03adb4d39f2478c121d9b3146e548ffe0ace068bf',
}
PROFILE_FIELDS = {
    'id', 'device_sha256', 'usb_serial_sha256', 'model_id',
    'installed_receipt_sha256', 'normal', 'recovery', 'history_schema',
    'history_sha256', 'system_bytes',
}
PROOF_FIELDS = {'id', 'nonce', 'upg', 'manifest', 'checks', 'policy', 'backups'}


def _inventory(files, expected):
    need(isinstance(files, dict) and 1 <= len(files) <= 20000)
    need(sha(canonical(files)) == token(expected), '安装文件清单与已审核版本不符')
    need(set(layout.REQUIRED + archive.RUNTIME_REQUIRED) <= set(files))
    need(len({n.casefold() for n in files}) == len(files))
    for name, row in files.items():
        need(layout.allowed(name) and set(row) == {'sha256', 'mode', 'size'})
        token(row['sha256'])
        need(type(row['size']) is int and 0 <= row['size'] <= 128 * 1024**2)
        need(type(row['mode']) is int and row['mode'] in (0o644, 0o755))
    checks = ''.join(row['sha256']+'  /'+name+'\n' for name, row in sorted(files.items())
                     if name != contract.CHECKS).encode('ascii')
    need(files.get(contract.CHECKS) == dict(sha256=sha(checks), size=len(checks), mode=0o644),
         '安装清单的文件校验表不完整')


def verify_previous(previous):
    """Verify the completed PC record against the compiled public catalogue."""
    try:
        need(isinstance(previous, dict) and previous.get('verified') is True)
        p, prior = previous['profile'], previous['prior']
        need(isinstance(p, dict) and set(p) == PROFILE_FIELDS)
        need(isinstance(prior, dict) and set(prior) == PROOF_FIELDS)
        contract.model_info(p['model_id'])
        need(token(p['id'], 16) == prior['id'])
        need(type(p['history_schema']) is int and type(p['system_bytes']) is int)
        native_recovery.validate(p)
        need(p['recovery'] == contract.RECOVERY, '恢复环境与支持的接口不符')
        # The installed boot partition is private. It must also match the live
        # partition and RX boot backup; the common interfaces are pinned here.
        boot = token(p['normal']['/emmc@bootimg'])
        need(boot != contract.BOOT and p['normal'] == contract.normal(boot),
             '当前系统与已安装来源的接口不符')
        need(prior['policy'] in ('full', 'explicit-skip'))
        for key in PROOF_FIELDS - {'id', 'policy'}:
            token(prior[key])
        source = previous['version']
        need(version(source) <= version(contract.TARGET), '不能降级')
        expected = TRUSTED_SOURCES.get(source)
        if source == contract.TARGET:
            need(expected is None or expected == contract.INVENTORY)
            expected = contract.INVENTORY
        need(expected is not None, '当前安装来源尚无经过审核的升级清单')
        _inventory(previous['files'], expected)
        need(prior['checks'] == previous['files'][contract.CHECKS]['sha256'])
        return previous
    except (KeyError, TypeError, AttributeError, RecursionError, OverflowError):
        raise ValueError('上次安装记录缺失或格式不正确') from None


def _changes(before, after):
    # The native transaction supports additions and replacements. Deletions
    # need a separately reviewed ownership and rollback contract.
    need(before.keys() <= after.keys(), '升级目标缺少现有文件，无法安全保留原件')
    rows = []
    for name, new in sorted(after.items()):
        old = before.get(name, {})
        rows.append(dict(path=name, before=old.get('sha256'), before_size=old.get('size', 0),
                         before_mode=old.get('mode'), after=new['sha256'],
                         mode=new['mode'], size=new['size']))
    return rows


def build_upgrade(previous, bundle, directory, ident, history_sha256, target, *, repair=False):
    """Return native metadata, or None for a same-version check by default.

    Explicit same-version repair renews the completion files and transaction.
    Verified identical application files are reused by the native engine.
    Directory must be a fresh destination. Never update an existing operation
    or auto-resume a transfer. The temporary full archive stays on the PC.
    """
    need(type(repair) is bool)
    record = deepcopy(verify_previous(previous))
    p = record['profile']
    need(target == contract.TARGET, '目标版本与当前安装程序不符')
    need(token(history_sha256) == p['history_sha256'], '上次完成后事务记录发生变化')
    bundle = Path(bundle)
    need(bundle.is_file() and not bundle.is_symlink())
    target_manifest = contract.inspect_bundle(bundle)
    files = target_manifest['files']
    _inventory(files, contract.INVENTORY)
    if record['version'] == target:
        need(record['files'] == files)
        if not repair:
            return None
    else:
        need(not repair, '同版本重装仅适用于已核验的当前版本')
        need(version(record['version']) < version(target))
    need(token(ident, 16) != p['id'], '升级事务编号已使用')
    prior = record['prior']
    profile = dict(p, id=ident, superseded_upg_sha256=prior['upg'],
                   release={'from': record['version'], 'to': target, 'prior': prior})
    need(transition(profile) == ('repair' if repair else 'upgrade'))
    rows = _changes(record['files'], files)
    destination = Path(directory).absolute()
    need(not destination.exists() and not destination.is_symlink(), '保留已有升级目录')
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='rx-archive-') as work:
        full = Path(work) / 'payload.tar.gz'
        archived = firmware_payload.make_archive(bundle, full)
        need(archived['files'] == len(rows) and archive.file_sha(bundle) == contract.BUNDLE)
        metadata = native_recovery.build(profile, full, rows, destination)
    need(native_recovery.verify_built_package(destination) == metadata, '升级包回读校验失败')
    raw = (destination / 'manifest.json').read_bytes()
    parsed = json.loads(raw)
    need(sha(raw) == metadata['manifest_sha256'] and parsed['profile'] == profile
         and parsed['files'] == rows and metadata['id'] == ident, '升级包与当前安装事务不一致')
    return metadata
