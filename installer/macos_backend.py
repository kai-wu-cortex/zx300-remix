"""JSON event backend for the native Mac installer. No raw USB/bootstrap writes.

The Mac route requires the pinned Wampy environment with root USB ADB already
enabled. It never treats a mounted WALKMAN volume as a flashable device.
"""
from pathlib import Path
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zipfile
import setup_walkman_one as shared
from first_install.archive import assemble, download, inspect, file_sha
from remix import require

full = shared.full


def event(kind, **fields):
    print(json.dumps(dict(kind=kind, **fields), ensure_ascii=False), flush=True)


def phase(title, progress):
    event('phase', title=title, progress=progress)


@contextlib.contextmanager
def lock(work):
    work.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (work / 'operation.lock').open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('另一个安装任务正在使用此工作目录。请等待它结束。')
        yield


def receipt_path(work):
    return work / 'mac-session.json'


def read_state(work):
    p = receipt_path(work)
    if not p.exists(): return None
    state = json.loads(p.read_text(encoding='utf-8'))
    require(state.get('schema') == 1 and state.get('stage') in
            ('installing', 'installed', 'activation-requested', 'verified', 'rolling-back', 'rolled-back', 'rollback-reboot-requested', 'rollback-verified'), '安装记录格式无效。保留工作目录，不要删除后重刷。')
    require(re.fullmatch('[0-9a-f]{64}', state.get('device_sha256', '')), '安装记录设备标识无效。')
    return state


def write_state(work, state):
    p = receipt_path(work)
    with p.with_suffix('.new').open('w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.flush(); os.fsync(f.fileno())
    os.replace(p.with_suffix('.new'), p)


def device(adb, serial):
    require(serial and re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', serial), '请先检查并选择 ZX300。')
    d = full.FullDevice(serial, adb)
    d.shell_timeout = 15
    return d


def same_device(state, serial):
    require(state['device_sha256'] == hashlib.sha256(serial.encode()).hexdigest(), '此安装记录属于另一台设备。停止操作。')


def probe(adb, work):
    phase('正在检查 USB ADB 与固件接口', 0.1)
    rows = subprocess.check_output([adb, 'devices'], text=True, timeout=15).splitlines()[1:]
    online = [r.split()[0] for r in rows if len(r.split()) == 2 and r.split()[1] == 'device']
    if not online:
        event('device', state='bootstrap-required', model='', serial='', detail='没有可用的 USB ADB。原厂系统无需 Walkman One：请先在 Windows/Linux 安装对应 Wampy v1.14.1；已有 Wampy 请开启 ADB、正常重启并关闭大容量存储。')
        return
    require(len(online) == 1, '检测到多台 ADB 设备，请断开其他手机或播放器后重新检查。')
    d = device(adb, online[0])
    mid = full.check(d, False)
    installed = d.shell('if test -f /data/zx300-remix-first/complete && test ! -f /data/zx300-remix-first/rolled-back; then echo yes; else echo no; fi') == 'yes'
    state = read_state(work)
    if state:
        same_device(state, online[0])
        mode = 'installed' if state['stage'] == 'verified' else 'recovery'
        detail = '找到此设备的安装记录：' + state['stage'] + '。请使用启动检查或恢复入口。'
    elif installed:
        mode = 'installed'; detail = '已安装 Remix。首次安装不会覆盖现有环境，可以验证运行状态。'
    else:
        full.check(d)
        mode = 'ready'; detail = '机型、固件接口和 Wampy 校验通过。暂停播放后可以安装。'
    event('device', state=mode, model=shared.MODEL_IDS[mid], serial=online[0], detail=detail)
    phase('设备检查完成', 1)


def prepare(work):
    phase('校验内置应用与运行库', 0.15)
    cache = work / 'downloads'; cache.mkdir(exist_ok=True)
    if shared.offline.enabled():
        target = shared.offline.prepare_full(work, shared.CORE['sha256'])
    else:
        core = download(shared.CORE['url'], shared.CORE['sha256'], cache)
        target = shared.prepare_cached(core, work, cache)
    phase('校验完整安装包', 0.75)
    inspect(target)
    event('package', path=str(target), detail='完整安装包已校验，可在安装时复用。')
    phase('安装包准备完成', 1)
    return target


def verify(d):
    full.check(d, False)
    d.shell('test -f /data/zx300-remix-first/complete && test ! -f /data/zx300-remix-first/rolled-back')
    shared.wait_activation(d, 120)


def finish(d, work, state, rollback=False):
    waiting = 'rollback-reboot-requested' if rollback else 'activation-requested'
    done = 'rollback-verified' if rollback else 'verified'
    phase('等待播放器重启并检查启动状态，请保持 USB 连接', 0.9)
    if state['stage'] != waiting:
        require(state['stage'] == ('rolled-back' if rollback else 'installed'), '不能自动恢复此阶段，请使用备份恢复入口。')
        # Persist before reboot: a lost USB reply never authorizes another reboot.
        state['stage'] = waiting; write_state(work, state)
        subprocess.run(d.prefix + ['reboot'], check=True, timeout=30)
        time.sleep(8)
    if rollback:
        deadline = time.monotonic() + 120
        while True:
            try:
                full.check(d, False)
                d.shell('test -f /data/zx300-remix-first/rolled-back')
                r = json.loads((work / 'remix-backup/receipt.json').read_text())
                require(d.shell(full.B + ' sha256sum /' + full.APPCFG).split()[0] == r['originals']['appcfg'], 'Sony 入口尚未恢复')
                break
            except (ValueError, subprocess.SubprocessError):
                if time.monotonic() >= deadline: raise ValueError('恢复已写入，但启动检查超时。保留目录，连接后继续检查；不会再次重启。')
                time.sleep(3)
    else: verify(d)
    state['stage'] = done; write_state(work, state)
    phase('恢复并启动检查完成' if rollback else '安装并启动检查完成', 1)
    event('complete', title='已恢复安装前的 Wampy / Sony 环境' if rollback else 'Remix 已安装。请在播放器检查触控、音频和网络。')


def install(a):
    require(a.confirmed, '安装需要在界面确认。')
    require(read_state(a.work) is None, '此目录已有安装事务。请选择继续检查或备份恢复，不能重复安装。')
    stock = a.stock_backup
    require(stock is not None and stock.is_dir() and any(p.is_file() and p.stat().st_size > 0 for p in stock.rglob('*')), '请选择已保存的原厂备份文件夹。程序只能检查非空，不能证明其完整可恢复。')
    d = device(a.adb, a.serial)
    phase('检查型号、Wampy 与播放状态', 0.05)
    full.check(d); full.idle(d)
    target = prepare(a.work)
    phase('执行安装预检', 0.4)
    full.install(d, target, a.work / 'remix-backup', False)
    state = {'schema': 1, 'stage': 'installing', 'device_sha256': hashlib.sha256(a.serial.encode()).hexdigest(), 'bundle_sha256': file_sha(target), 'stock_backup': str(stock.resolve())}
    require(not (a.work / 'remix-backup').exists(), '备份目录已存在，不会覆盖。请选择对应的恢复流程。')
    write_state(a.work, state)
    phase('备份并写入组件，请勿断开 USB 或关闭程序', 0.55)
    d.shell_timeout = 900
    full.install(d, target, a.work / 'remix-backup', True)
    state['stage'] = 'installed'; write_state(a.work, state)
    d.shell_timeout = 15
    finish(d, a.work, state)


def recover(a):
    state = read_state(a.work)
    require(state is not None, '当前工作目录没有安装记录。')
    same_device(state, a.serial)
    d = device(a.adb, a.serial)
    if a.action == 'resume':
        require(state['stage'] in ('installed', 'activation-requested', 'rolled-back', 'rollback-reboot-requested'), '此阶段不能自动继续。写入中断请先检查备份并恢复。')
        finish(d, a.work, state, state['stage'].startswith('rollback') or state['stage'] == 'rolled-back')
    else:
        require(a.confirmed, '恢复需要在界面确认。')
        require(state['stage'] not in ('rolling-back', 'rolled-back', 'rollback-reboot-requested', 'rollback-verified'), '恢复已执行或中断。不要重复写入；已恢复时可继续启动检查，中断时保留日志排查。')
        phase('核对当前设备和原始备份', 0.2)
        full.rollback(d, a.work / 'remix-backup', False)
        full.idle(d)
        state['stage'] = 'rolling-back'; write_state(a.work, state)
        phase('正在恢复 Sony / Wampy 入口', 0.6)
        d.shell_timeout = 900
        full.rollback(d, a.work / 'remix-backup', True)
        state['stage'] = 'rolled-back'; write_state(a.work, state)
        d.shell_timeout = 15
        finish(d, a.work, state, True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['probe', 'prepare', 'install', 'resume', 'rollback', 'verify', 'self-test'])
    p.add_argument('--adb', required=True); p.add_argument('--work', type=Path, required=True)
    p.add_argument('--serial'); p.add_argument('--stock-backup', type=Path); p.add_argument('--confirmed', action='store_true')
    a = p.parse_args(); a.work = a.work.expanduser().resolve()
    if a.action == 'self-test':
        import ssl, lzma
        assert lzma.decompress(lzma.compress(b'mac')) == b'mac'
        require(ssl.create_default_context().cert_store_stats()['x509_ca'] > 0, '内置 HTTPS 根证书不可用')
        subprocess.run([a.adb, 'version'], check=True, timeout=15)
        event('complete', title='内置环境自检通过；未发送 USB 指令。'); return
    with lock(a.work):
        if a.action == 'probe': probe(a.adb, a.work)
        elif a.action == 'prepare': prepare(a.work)
        elif a.action == 'install': install(a)
        elif a.action in ('resume', 'rollback'): recover(a)
        else:
            phase('验证已安装服务', 0.2)
            verify(device(a.adb, a.serial)); phase('启动验证完成', 1)
            event('complete', title='已安装标记、启动器、视频控制器与 Sony 显示库均通过检查。')


if __name__ == '__main__':
    try: main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as e:
        event('error', title=str(e)); sys.exit(1)
