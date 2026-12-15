"""Private, per-run observations. No device identifier belongs in the public EXE."""
import re
import subprocess
import time
import uuid
from pathlib import Path
from restore_evidence import verify_rx
from portable_contract import (APP, BOOT, BUSYBOX, LOCK, MIB, MODEL, RECOVERY, STOCK,
                               SYSTEM, history_command, need, restored_paths, sha, token, model_info)
from native_recovery import HISTORY_NATIVE

B = '/system/xbin/busybox'


def run(args, timeout=30, cwd=None):
    p = subprocess.run(list(map(str,args)), cwd=cwd, timeout=timeout, stdin=subprocess.DEVNULL, capture_output=True,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    need(p.returncode == 0, 'USB 通信中断，请保留当前安装记录')
    return p.stdout


class DiscoveryError(ValueError):
    """Discovery stopped before this attempt could stage an update."""


class NoAdb(DiscoveryError):
    """No ADB endpoint after the initial wait. Stock can present as storage only."""


def _observation(adb, timeout):
    # Only retry an empty, well-formed table or a single local offline entry.
    try:
        raw = run([adb, 'devices'], timeout=timeout)
    except subprocess.TimeoutExpired:
        raise DiscoveryError('读取 ADB 设备列表超时，请检查本机 ADB 服务和 USB 驱动。') from None
    except OSError:
        raise DiscoveryError('无法启动内置 ADB，请检查安装包完整性和 Windows 运行环境。') from None
    except ValueError:
        raise DiscoveryError('无法读取本机 ADB 设备列表，请检查 ADB 服务是否正常。') from None
    rows = [line.strip() for line in raw.splitlines() if line.strip()]
    if not rows or rows[0] != b'List of devices attached':
        raise DiscoveryError('ADB 设备列表格式异常，无法确认连接的设备数量。')
    if len(rows) == 1:
        return None, False
    if len(rows) > 2:
        raise DiscoveryError('检测到多个 ADB 连接（含离线设备）。请仅保留目标播放器，检查手机、模拟器和无线调试连接。')
    fields = rows[1].split()
    if len(fields) != 2 or not rows[1].isascii():
        raise DiscoveryError('ADB 设备信息格式异常，无法确认播放器身份。')
    serial, state = fields
    if re.fullmatch(rb'emulator-[0-9]+', serial):
        raise DiscoveryError('只检测到安卓模拟器，请退出模拟器并通过 USB 连接播放器。')
    if not re.fullmatch(rb'[a-zA-Z0-9_-]{4,64}', serial):
        raise DiscoveryError('无法确认本机 USB 设备身份，请使用直连数据线，勿使用网络调试。')
    if state == b'unauthorized':
        raise DiscoveryError('ADB 未授权，请核对连接的设备和调试授权，勿授权无关手机。')
    if state not in (b'device', b'offline'):
        raise DiscoveryError('设备未处于可用的 ADB 状态。请等待播放器正常启动，更新中请勿操作。')
    return Player(adb, serial.decode('ascii')), state == b'device'


def unique(adb, *, progress=None, expected=None):
    """Probe once during post-update polling. Only the two pre-write checks wait."""
    deadline = time.monotonic() + 15 if progress is not None else None
    while True:
        timeout = 10 if deadline is None else min(10, max(.1, deadline-time.monotonic()))
        d, ready = _observation(adb, timeout)
        if d is not None:
            if expected is not None and d.serial_digest != expected:
                raise DiscoveryError('设备身份发生变化，请核对最初连接的播放器。')
            expected = d.serial_digest
            if ready:
                return d
        if deadline is None or time.monotonic() >= deadline:
            if d is not None:
                raise DiscoveryError('播放器的 ADB 连接离线。请确认已正常启动、关闭 USB 存储共享，并检查数据线和驱动。')
            raise NoAdb('未检测到 ADB 设备或可识别的 WALKMAN 内置盘。\n'
                        '原厂机首次安装请开启 USB 大容量存储，选择内部存储。'
                        '\n已安装设备升级请关闭共享，检查数据线和 Windows ADB 驱动。')
        status = 'ADB 离线' if d is not None else '未检测到 ADB 设备'
        progress.title = status + '，正在等待连接…\n原厂首装请开启内置 USB 存储；升级请关闭共享。'
        time.sleep(min(1, max(0, deadline-time.monotonic())))


def path_check(path):
    need(re.fullmatch(r'/[A-Za-z0-9_./@+-]+',path) and '..' not in path)
    return path


class Player:
    def __init__(self,adb,serial):
        self.adb=adb
        self.prefix=[adb,'-s',serial]
        self.serial_digest=sha(serial.encode('ascii'))

    def raw(self,code,timeout=240):
        command='( set -eu\nB='+B+'\n'+code+'\n); rc=$?; echo PORTABLE_RC=$rc'
        data=run(self.prefix+['shell',command],timeout).replace(b'\r',b'')
        marker=b'PORTABLE_RC=0\n'
        need(data.endswith(marker),'播放器检查未通过，请保留原件及事务')
        return data[:-len(marker)]

    def shell(self,code,timeout=240):
        return self.raw(code,timeout).decode('utf-8').strip()

    def pull(self,remote,local):
        local=Path(local).absolute()
        need(not local.exists() and not local.is_symlink())
        run(self.prefix+['pull',path_check(remote),local.name],900,local.parent)

    def push(self,local,remote):
        local=Path(local).absolute()
        need(local.is_file() and not local.is_symlink())
        run(self.prefix+['push',local.name,path_check(remote)],900,local.parent)

    def digest(self,path):
        path_check(path)
        guard='' if path in ('/emmc@android','/emmc@bootimg','/emmc@recovery') else 'test -f '+path+'\ntest ! -L '+path+'\n'
        fields=self.shell(guard+'$B sha256sum '+path).split()
        need(len(fields)==2 and fields[1]==path)
        return token(fields[0])

    def reboot(self):
        run(self.prefix+['reboot'])

    def files(self,items):
        for path in items:
            path_check(path)
        lines=self.raw('\n'.join('test -f '+n+'\ntest ! -L '+n+
          '\ntest "$($B stat -c %s '+n+')" -le 262144\n$B cat '+n+
          '\n$B printf "\\036"' for n in items))
        parts=lines.split(b'\x1e')
        need(len(parts)==len(items)+1 and not parts[-1])
        return parts[:-1]


def basic(d):
    fields=d.shell('cat /proc/cmdline')
    models=re.findall(r'(?:^| )icx_pm_helper[.]icx_modelid=([^\s]+)',fields)
    need(len(models)==1,
         '此机型尚无经过核验的接口清单')
    model=models[0]
    model_info(model)
    values=re.findall(r'(?:^| )androidboot.serialno=([^ ]+)',fields)
    need(len(values)==1 and sha(values[0].encode())==d.serial_digest)
    boot=d.shell('cat /proc/sys/kernel/random/boot_id')
    need(str(uuid.UUID(boot))==boot and uuid.UUID(boot).int)
    d.shell(r'''test "$($B id -u)" = 0
test "$(/bin/nvpflag -x fup)" = 0xFFFFFFFF
test "$(/bin/nvpflag -x fur)" = 0x4C504D43
test "$(/bin/nvpstr ufn)" = NW_WM_FW
test -z "$($B cat /sys/class/android_usb/android0/f_mass_storage/lun*/file)"
$B grep -Eq '^/emmc@android /system ext4 ro,' /proc/mounts
$B grep -Eq '^/emmc@contents /contents vfat rw,' /proc/mounts
test ! -e /tmp/zx300-ui
test ! -e /tmp/zx300-wiliwili/active
for f in /proc/asound/card0/pcm*p/sub0/status; do test "$($B cat "$f")" = closed; done
for f in /contents/NW_WM_FW.UPG.remix-part /contents/ZX300_REMIX_DISABLE /opt2/stock/conf_bk /contents/CFW /contents/userdata /contents/steps; do test ! -e "$f"; test ! -L "$f"; done
test ! -L /contents/userdata.tar.gz
test ! -e /contents/userdata.tar.gz || test -f /contents/userdata.tar.gz
test "$($B readlink /emmc@android)" = /dev/block/mmcblk0p19
test "$($B readlink /emmc@bootimg)" = /dev/block/mmcblk0p8
test "$($B readlink /emmc@recovery)" = /dev/block/mmcblk0p9
test "$($B cat /sys/class/block/mmcblk0p19/size)" = 1638400
test "$($B cat /sys/class/block/mmcblk0p8/size)" = 32768
test "$($B cat /sys/class/block/mmcblk0p9/size)" = 32768
''' + LOCK)
    capacity=int(d.shell('cat /sys/class/power_supply/battery/capacity'))
    need(50<=capacity<=100,'请先充电至 50% 以上')
    unit,blocks=map(int,d.shell('$B stat -f -c "%S %a" /contents').split())
    need(512<=unit<=65536 and unit & (unit-1)==0 and blocks>0)
    need(d.digest(B)==BUSYBOX and d.digest('/emmc@recovery')==RECOVERY['/emmc@recovery'])
    return dict(boot=boot,model=model,allocation=unit,free=blocks*unit,battery=capacity)


def audit_rx(d,usb,head,*,new_boot_copy=None):
    token(head,16)
    output=d.shell('for d in /contents/RX*; do test -d "$d"; test ! -L "$d"; echo "$d"; done')
    ids=[token(s[len('/contents/RX'):],16) for s in output.splitlines() if s.startswith('/contents/RX')]
    need(0<len(ids)<=64 and len(set(ids))==len(ids) and head in ids)
    if new_boot_copy is not None:
        ident,boot=new_boot_copy
        need(ident!=head and ident in ids)
        boot_only(d,ident,boot)
        ids.remove(ident)
    active=None
    expected=set()
    missing=0
    for ident in ids:
        root='/contents/RX'+ident+'/'
        private='/data/zx300-remix-'+('native' if head==ident else 'verified-'+ident)+'/'
        readings=d.files([root+x for x in ('request.txt','result.txt','host-confirmed.txt','state','system-backup-policy')]
                         +[private+x for x in ('pending','backups.sha256','boot.sha256')])
        proof=verify_rx(ident,usb,*readings)
        request='/contents/ZX300-Remix.request.'+ident
        if d.shell('if test -f '+request+'; then echo yes; fi')!='yes':
            request='/contents/ZX300-Remix.request'
            missing+=1
        expected.add(request)
        need(d.digest(request)==sha(readings[0]))
        d.shell('test ! -L '+private.rstrip('/')+'\ntest ! -L '+root+'backup\n'
                'test "$($B sha256sum '+private+'backups.sha256 | $B cut -d " " -f1)" = '+proof['backups']+
                '\n$B sha256sum -c '+private+'backups.sha256 >/dev/null')
        if ident==head:
            active=proof
    requests=set(d.shell('for f in /contents/ZX300-Remix.request*; do echo "$f"; done').splitlines())
    need(missing<=1 and requests==expected)
    return dict(active,id=head),len(ids)


def boot_only(d,ident,boot):
    """The only recoverable pre-request RX state. No staging, even partial."""
    tx='/contents/RX'+token(ident,16)
    name='/contents/ZX300-Remix.request.'+ident
    path=tx+'/boot-before.img'
    d.shell(LOCK+'\ntest -d '+tx+'\ntest ! -L '+tx+
            '\ntest ! -e '+name+'\ntest ! -L '+name+
            '\ntest ! -e /contents/NW_WM_FW.UPG\ntest ! -L /contents/NW_WM_FW.UPG')
    need(d.raw('$B find '+tx+' -mindepth 1 -maxdepth 1')==(path+'\n').encode())
    need(d.digest(path)==token(boot)==d.digest('/emmc@bootimg'))


def restored_source(d,record,ident):
    p,j=record['profile'],record['journal']
    files=restored_paths(record)
    need(d.serial_digest==p['device_sha256'])
    facts=basic(d)
    need(facts['model']==p['model_id'],'当前机型与恢复记录不一致')
    tx='/contents/ZX300-FIRST-'+token(ident,16)
    d.shell('for f in '+tx+' /contents/RX'+ident+' /contents/ZX300-Remix.request.'+ident+
            ' /contents/NW_WM_FW.UPG /system/vendor/rockbox-zx300 /system/vendor/unknown321 /system/vendor/sony/bin/ZX300NativeUI'
            ' /data/zx300-remix-first/rolled-back /data/zx300-remix-verified-'+token(j['prior'],16)+
            '; do test ! -e "$f"; test ! -L "$f"; done\n'
            'test -d /data/rockbox-zx300\ntest -f /data/rockbox-zx300/enabled\n'
            'for f in /contents/.wiliwili-zx300 /contents/.astrapod-zx300/fonts-r14; do '
            'test ! -L "$f"; if test -e "$f"; then test -d "$f"; test -z "$($B find "$f" ! -type d)"; fi; done')
    need(d.digest('/emmc@bootimg')==BOOT, '启动分区与 Sony 2.02 不一致')
    for name,h in {**STOCK, **files}.items():
        need(d.digest(name)==h, '恢复回执或接口摘要不匹配')
    history=history_command(j['remote'],tx)
    need(sha(d.raw(history))==record['history_sha256'], '历史事务发生变化')
    prior,count=audit_rx(d,p['usb_serial_sha256'],j['prior'])
    need(prior.pop('boot')==j['boot_backup_sha256'] and prior==p['release']['prior'])
    need(d.digest('/emmc@android')==SYSTEM,'完整系统分区与 Sony 2.02 不一致')
    d.shell('test -f /data/rockbox-zx300/network/random-seed\ntest ! -L /data/rockbox-zx300/network/random-seed\n'
            'test ! -e /system/vendor/sony/lib/libprotobuf.so.32\ntest ! -L /system/vendor/sony/lib/libprotobuf.so.32\n'
            'test "$($B df -k /system | $B awk \'END{print $4}\')" -ge 196608\n'
            'test "$($B df -k /opt2 | $B awk \'END{print $4}\')" -ge 65536\n'
            'test "$($B df -k /data | $B awk \'END{print $4}\')" -ge 1024')
    need(d.shell('cat /proc/sys/kernel/random/boot_id')==facts['boot'])
    return dict(facts,transactions=count,source='restored-stock',interfaces=len(STOCK))
