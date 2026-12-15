"""Presentation and USB transport. Only Sony's original UI activates updates."""
import contextlib
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import re
import stat
import subprocess
import threading
import time
import uuid

from first_install.archive import file_sha
from inspect_distribution_device import (ReadOnlyScsi, WindowsVolume, kernel32,
                                         plain_directory, plain_stat, root_inventory, InspectionError)
from portable_contract import MODEL, model_info, need, token, sha
from portable_package import check_tree, write_new


def message(body, flags=0x40):
    return c.windll.user32.MessageBoxW(None,body,'ZX300 Remix  ·  Sony 2.02',flags | 0x10000)


def local_application_data():
    """Use the current user's existing Windows folder without creating one."""
    folder=c.create_unicode_buffer(260)
    get=c.windll.shell32.SHGetFolderPathW
    get.argtypes=[w.HWND,c.c_int,w.HANDLE,w.DWORD,w.LPWSTR]
    get.restype=c.c_long
    need(get(None,0x001c,None,0,folder)==0 and folder.value,'无法定位当前 Windows 用户的本地安装记录。')
    return Path(folder.value)


def restore_directory():
    """Existing restored devices only. Select an archive folder, never a JSON file."""
    class Browse(c.Structure):
        _fields_=[('owner',w.HWND),('root',w.LPVOID),('display',w.LPWSTR),
                  ('title',w.LPCWSTR),('flags',w.UINT),('callback',w.LPVOID),
                  ('param',w.LPARAM),('image',c.c_int)]
    shell=c.windll.shell32
    shell.SHBrowseForFolderW.argtypes=[c.POINTER(Browse)]
    shell.SHBrowseForFolderW.restype=w.LPVOID
    shell.SHGetPathFromIDListW.argtypes=[w.LPVOID,w.LPWSTR]
    c.windll.ole32.CoTaskMemFree.argtypes=[w.LPVOID]
    display=c.create_unicode_buffer(260)
    info=Browse()
    info.display=c.cast(display,w.LPWSTR)
    info.title='检测到本项目的恢复记录。重装请选择这台播放器的完整原厂恢复目录。'
    info.flags=0x0001|0x0010|0x0200
    item=shell.SHBrowseForFolderW(c.byref(info))
    if not item:
        return None
    try:
        buf=c.create_unicode_buffer(260)
        need(shell.SHGetPathFromIDListW(item,buf) and buf.value,'无法访问本机恢复目录。')
        return Path(buf.value)
    finally:
        c.windll.ole32.CoTaskMemFree(item)


class Progress:
    """A non-modal text status while checks run. Never capture keyboard focus."""
    def __init__(self):
        self.ready = threading.Event()
        self.done = threading.Event()
        self.title = '正在核对本机安装包…'
        self.show = True

    def _run(self):
        u=c.windll.user32
        u.CreateWindowExW.restype=w.HWND
        width,height=452,94
        hwnd=w.HWND(u.CreateWindowExW(0x08000088,'STATIC',self.title,0x80800001,
          (u.GetSystemMetrics(0)-width)//2,(u.GetSystemMetrics(1)-height)//2,
          width,height,None,None,None,None))
        self.ready.set()
        if not hwnd:
            return
        last=None
        msg=w.MSG()
        while not self.done.wait(.06):
            value=(self.title,self.show)
            if value!=last:
                u.SetWindowTextW(hwnd,'\nZX300 Remix  ·  Sony 2.02\n'+self.title)
                u.ShowWindow(hwnd,4 if self.show else 0)
                last=value
            while u.PeekMessageW(c.byref(msg),None,0,0,1):
                u.TranslateMessage(c.byref(msg))
                u.DispatchMessageW(c.byref(msg))
        u.DestroyWindow(hwnd)

    def __enter__(self):
        self.thread=threading.Thread(target=self._run,daemon=True)
        self.thread.start()
        self.ready.wait(3)
        return self

    def __exit__(self,*unused):
        self.done.set()
        self.thread.join(2)


@contextlib.contextmanager
def exclusive():
    k=kernel32()
    k.CreateMutexW.restype=w.HANDLE
    k.CreateMutexW.argtypes=[w.LPVOID,w.BOOL,w.LPCWSTR]
    handle=k.CreateMutexW(None,True,'Local\\ZX300RemixPortable-Sony')
    error=c.get_last_error()
    need(handle, '无法创建安装互斥锁')
    try:
        need(error!=183, '另一个重装程序正在运行，请勿同时打开多个安装器。')
        yield
    finally:
        if error!=183:
            k.ReleaseMutex(w.HANDLE(handle))
        k.CloseHandle(handle)


def private_directory(dest):
    """Create a new administrative work directory for this transaction only."""
    class SA(c.Structure):
        _fields_=[('size',w.DWORD),('descriptor',c.c_void_p),('inherit',w.BOOL)]
    adv=c.WinDLL('advapi32',use_last_error=True)
    k=kernel32()
    ptr=c.c_void_p()
    need(adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        'D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)',1,c.byref(ptr),None))
    try:
        attrs=SA(c.sizeof(SA),ptr,False)
        need(k.CreateDirectoryW(str(dest),c.byref(attrs)), '不能新建受保护的本地事务文件夹')
    finally:
        k.LocalFree(ptr)
    plain_directory(dest)


def flush(drive):
    k=kernel32()
    h=k.CreateFileW('\\\\.\\'+drive,0xC0000000,3,None,3,0,None)
    need(h!=c.c_void_p(-1).value)
    try:
        need(k.FlushFileBuffers(w.HANDLE(h)),'无法确认 USB 文件已写入，未启动 Sony 更新')
    finally:
        k.CloseHandle(h)


def _walkman_nodes():
    """Enumerate present disk interfaces and their parent IDs, never media files."""
    # SP_DEVINFO_DATA and SP_DEVICE_INTERFACE_DATA have the same field layouts.
    # DEVINST is the third field of SP_DEVINFO_DATA (not a handle).
    class Info(c.Structure):
        _fields_ = [('size',w.DWORD), ('guid',c.c_ubyte*16),
                    ('value',w.DWORD), ('reserved',c.c_size_t)]

    api = c.WinDLL('setupapi.dll',use_last_error=True)
    cm = c.WinDLL('cfgmgr32.dll',use_last_error=True)
    api.SetupDiGetClassDevsW.argtypes = [w.LPVOID,w.LPCWSTR,w.HWND,w.DWORD]
    api.SetupDiGetClassDevsW.restype = w.HANDLE
    api.SetupDiDestroyDeviceInfoList.argtypes = [w.HANDLE]
    api.SetupDiEnumDeviceInterfaces.argtypes = [w.HANDLE,w.LPVOID,w.LPVOID,w.DWORD,c.POINTER(Info)]
    api.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        w.HANDLE,c.POINTER(Info),w.LPVOID,w.DWORD,c.POINTER(w.DWORD),c.POINTER(Info)]
    cm.CM_Get_Device_IDW.argtypes = [w.DWORD,w.LPWSTR,w.ULONG,w.ULONG]
    cm.CM_Get_Parent.argtypes = [c.POINTER(w.DWORD),w.DWORD,w.ULONG]
    error = '无法核对 Windows 磁盘和 USB 设备的对应关系。'

    def instance(dev):
        name = c.create_unicode_buffer(512)
        need(cm.CM_Get_Device_IDW(dev,name,len(name),0)==0 and name.value,error)
        return name.value

    def parent(dev):
        result = w.DWORD()
        need(cm.CM_Get_Parent(c.byref(result),dev,0)==0,error)
        return result.value

    guid = (c.c_ubyte*16).from_buffer_copy(uuid.UUID('53f56307-b6bf-11d0-94f2-00a0c91efb8b').bytes_le)
    devices = api.SetupDiGetClassDevsW(guid,None,None,0x12)  # PRESENT | DEVICEINTERFACE
    need(devices and devices!=c.c_void_p(-1).value,error)
    nodes = []
    try:
        for index in range(256):
            interface = Info(c.sizeof(Info))
            if not api.SetupDiEnumDeviceInterfaces(devices,None,guid,index,c.byref(interface)):
                need(c.get_last_error()==259,error)  # ERROR_NO_MORE_ITEMS
                return nodes
            device = Info(c.sizeof(Info))
            detail = c.create_string_buffer(32768)
            # SP_DEVICE_INTERFACE_DETAIL_DATA_W.cbSize includes the first WCHAR
            # plus architecture-dependent padding. DevicePath starts at byte 4.
            w.DWORD.from_buffer(detail).value = 8 if c.sizeof(c.c_void_p)==8 else 6
            required = w.DWORD()
            need(api.SetupDiGetDeviceInterfaceDetailW(devices,c.byref(interface),detail,
                 len(detail),c.byref(required),c.byref(device)),error)
            disk = instance(device.value)
            if not disk.upper().startswith(r'USBSTOR\DISK&VEN_SONY&PROD_WALKMAN'):
                continue
            need(6<=required.value<=len(detail),error)
            path = c.wstring_at(c.addressof(detail)+4,(required.value-4)//2).split('\0',1)[0]
            need(path.startswith('\\\\?\\'),error)
            usb = parent(device.value)
            ids = [instance(usb)]
            if '&MI_' in ids[0].upper().partition('\\')[2].partition('\\')[0]:
                ids.append(instance(parent(usb)))
            nodes.append((disk,tuple(ids),path))
        raise ValueError(error)
    finally:
        api.SetupDiDestroyDeviceInfoList(devices)


def _disk_number(path):
    """Only IOCTL_STORAGE_GET_DEVICE_NUMBER, with zero requested access."""
    k = kernel32()
    handle = k.CreateFileW(path,0,7,None,3,0,None)
    if handle in (None,c.c_void_p(-1).value):
        return None  # May be a removable drive with no medium.
    number = (w.DWORD*3)()
    count = w.DWORD()
    try:
        ok = k.DeviceIoControl(handle,0x002D1080,None,0,c.byref(number),c.sizeof(number),
                               c.byref(count),None)
    finally:
        k.CloseHandle(handle)
    if not ok or count.value!=c.sizeof(number) or number[0]!=7 or number[1]==0xffffffff:
        return None
    return number[1]


def _removable_drives():
    k = kernel32()
    mask = k.GetLogicalDrives()
    need(mask,'无法列出 Windows 盘符。')
    for n in range(26):
        if mask & (1<<n):
            drive = chr(n+65)+':'
            if k.GetDriveTypeW(drive+'\\')==2:
                yield drive


def _primary_node():
    # Sony 2.02 maps /emmc@contents to lun/file and /contents_ext to
    # lun1/file. An SD card can share the player identity and volume label.
    # Use the USBSTOR LUN suffix before opening any filesystem root.
    owners = set()
    primary = []
    error = '无法确认 WALKMAN 的 USB 父设备或内置盘，请核对设备连接。'
    for disk, parents, path in _walkman_nodes():
        lun = re.fullmatch(r'USBSTOR\\DISK&VEN_SONY&PROD_WALKMAN&REV_[^\\]+\\[^\\]+&([01])',disk,re.I)
        need(lun and len(parents) in (1,2),error)
        physical = re.fullmatch(r'USB\\VID_054C&PID_(0B8B|0B8D|0C70)\\([A-Za-z0-9_-]{4,64})',
                                parents[-1],re.I|re.ASCII)
        need(physical,error)
        if len(parents)==2:
            prefix = parents[-1].rsplit('\\',1)[0]+'&MI_00\\'
            need(parents[0].upper().startswith(prefix.upper()),error)
        # Hash the original case-sensitive physical serial, not the MI_00
        # instance, the disk serial, or the separate DNK serial.
        device = sha(physical[2].encode('ascii'))
        owners.add((physical[1].upper(),device))
        if lun[1]=='0':
            primary.append((path,device))
    need(len(owners)<=1 and len(primary)<=1,'检测到多个 WALKMAN，请只连接目标播放器。')
    return primary[0] if primary else None


def _mounted_primary(primary=None):
    if primary is None:
        primary=_primary_node()
    if primary is None:
        return None
    path,device = primary
    number = _disk_number(path)
    if number is None:
        raise InspectionError('volume-mapping-unavailable')
    drives = [d for d in _removable_drives() if _disk_number('\\\\.\\'+d)==number]
    need(len(drives)<=1,'一个 WALKMAN 内置盘对应多个卷，不能确定目标。')
    if not drives:
        raise InspectionError('volume-mapping-unavailable')
    return drives[0],number,device


def mounted_device():
    """PnP hint only. Do not open an empty disk interface to recognize an upgrade."""
    target = _primary_node()
    return target[1] if target else None


def storage_history(root):
    """Classify known conflicts without treating filenames as verified receipts."""
    inv = root_inventory(root)
    # This coordinator exclusively uses the transaction's embedded archive.
    # root_inventory has already rejected non-files and reparse points.
    pending=[item['name'] for item in inv['update_files'] if item['name']!='userdata.tar.gz']
    if pending:
        names = '、'.join(pending)
        raise ValueError('内置盘已有更新文件 '+names+'。请保留文件并核对上次更新结果，勿重复刷写。')
    markers = {item['name'] for item in inv['markers']}
    if markers & {'CFW','userdata','steps','ZX300_REMIX_DISABLE'}:
        raise ValueError('内置盘有其他固件或停用标记，请保留原件并核对系统状态。')
    return bool(markers or inv['transactions'] or inv['unrecognized_install_markers'])


def _volume_geometry(root):
    k = kernel32()
    k.GetVolumeInformationW.argtypes = [w.LPCWSTR,w.LPWSTR,w.DWORD,w.LPDWORD,
                                         w.LPDWORD,w.LPDWORD,w.LPWSTR,w.DWORD]
    k.GetDiskFreeSpaceW.argtypes = [w.LPCWSTR,w.LPDWORD,w.LPDWORD,w.LPDWORD,w.LPDWORD]
    label,fs = c.create_unicode_buffer(256),c.create_unicode_buffer(64)
    def check(ok,reason):
        if not ok and c.get_last_error() in (21,1112,1167):
            raise InspectionError('volume-mapping-unavailable')
        need(ok,reason)
    check(k.GetVolumeInformationW(str(root),label,len(label),None,None,None,fs,len(fs)),
          '无法读取 WALKMAN 内置卷信息。')
    sectors,size,free,total = (w.DWORD() for _ in range(4))
    check(k.GetDiskFreeSpaceW(str(root),c.byref(sectors),c.byref(size),c.byref(free),c.byref(total)),
          '无法读取 WALKMAN 内置盘簇大小。')
    return label.value.upper(),fs.value.upper(),sectors.value*size.value


def _first_snapshot(tool,pristine,primary):
    drive,number,device = _mounted_primary(primary)
    windows = WindowsVolume()
    mapping = windows.mapping(drive)
    root,signature = mapping['root'],mapping['signature']
    need(signature[1]==number,'WALKMAN 磁盘映射已改变。')
    model,usb = ReadOnlyScsi(tool,drive).identity()
    info = model_info(model)
    label,fs,allocation = _volume_geometry(root)
    space = windows.space(root)
    total,free = space['total_bytes'],space['free_bytes']
    need(label=='WALKMAN' and fs=='FAT32' and 512<=allocation<=65536 and
         allocation&(allocation-1)==0 and info['min_bytes']<=total<=info['max_bytes'] and
         0<=free<=total<=signature[3], '无法确认 '+info['name']+' 的内置 FAT32 卷，请勿选择 SD 卡。')
    if pristine:
        need(not storage_history(root),'内置盘已有安装记录。请保留原件，关闭共享后核对升级或重装。')
    need(windows.mapping(drive)==mapping,'WALKMAN 内置存储映射已改变。')
    return dict(selection=(drive,root,signature),device_sha256=device,usb_serial_sha256=token(usb),
                model=model,allocation=allocation,free=free,total=total)


def first_volume(tool, *, pristine=True):
    """Two independent read-only observations. No firmware or backup admission."""
    need(type(pristine) is bool)
    # Windows may publish the disk interface and drive letter several seconds
    # before FAT is ready. Keep the original USB identity even across retries.
    # A conflicting mapping, wrong model or genuine ACL failure stops at once.
    observations=[]
    expected=None
    retries=0
    while len(observations)<2:
        primary=_primary_node()
        need(primary,'未找到 WALKMAN 内部存储。请在播放器上开启 USB 大容量存储。')
        if expected is None:
            expected=primary[1]
        need(primary[1]==expected,'WALKMAN 设备身份已变化，请核对连接。')
        try:
            observations.append(_first_snapshot(tool,pristine,primary))
        except (InspectionError,OSError) as exc:
            transient=(isinstance(exc,InspectionError) and str(exc)=='volume-mapping-unavailable'
                       or getattr(exc,'winerror',None) in (21,1112,1167))
            if not transient or retries>=16:
                raise
            retries+=1
            time.sleep(min(1,0.25*retries))
    a,b=observations
    free = min(a.pop('free'),b.pop('free'))
    need(a==b,'WALKMAN 内置盘或设备身份已变化，请核对连接。')
    return dict(b,free=free)


def volume(tool,usb,*,device=None,model=MODEL):
    """An upgrade follows the player's internal LUN, never SD or a MUSIC folder."""
    model_info(model)
    target=_mounted_primary()
    need(target,'未找到 WALKMAN 内部存储，请在播放器上开启 USB 存储共享。')
    drive,number,physical=target
    need(device is None or physical==device,'USB 播放器发生变化，请检查连接。')
    windows=WindowsVolume()
    before=windows.mapping(drive)
    root,signature=before['root'],before['signature']
    need(signature[1]==number,'WALKMAN 磁盘映射已改变。')
    actual_model,actual=ReadOnlyScsi(tool,drive).identity()
    need(actual_model==model and actual==usb,'USB 机型或设备身份有变化，请检查连接。')
    tx=next((p for p in root.glob('RX*') if re.fullmatch('RX[0-9a-f]{16}',p.name)),None)
    need(tx is not None,'没有找到 WALKMAN 内置盘上的安装事务。')
    plain_directory(tx)
    need(windows.mapping(drive)==before and _mounted_primary()==target,'WALKMAN 内置盘或设备身份已变化。')
    return drive,root,signature


def wait_volume(tool,usb,timeout=120,*,device=None,model=MODEL):
    model_info(model)
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            return volume(tool,usb,device=device,model=model)
        except (ValueError,OSError,InspectionError):
            time.sleep(2)
    raise ValueError('未识别到唯一匹配的 WALKMAN 内部存储，请核对连接状态和盘符。')


def absent(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return
    raise ValueError('发现同名文件或历史事务，已保留原件')


def match(path,expected):
    info=plain_stat(path)
    need(info.st_size<=1024**3 and path.is_file() and file_sha(path)==expected,
         'USB 文件摘要与本机记录不一致')


def publish(tool,usb,selection,prior,code,ident,challenge,image,tx_request,record,required,*,device,model=MODEL):
    """Stage once on the re-identified internal drive and flush before launch."""
    token(ident,16)
    token(challenge)
    drive,root,_=selection
    need(volume(tool,usb,device=device,model=model)==selection)
    need(WindowsVolume().space(root)['free_bytes']>=required,'存储空间已发生变化，不能继续')
    for name in ('NW_WM_FW.UPG','NW_WM_FW.UPG.remix-part','CFW','ZX300_REMIX_DISABLE',
                 'userdata','steps','RX'+ident,'ZX300-Remix.request.'+ident,
                 'ZX300-FIRST-'+ident):
        absent(root/name)
    try:
        legacy=plain_stat(root/'userdata.tar.gz')
    except FileNotFoundError:
        pass
    else:
        need(stat.S_ISREG(legacy.st_mode),'旧归档类型异常，已保留原件。')
    predecessor=root/('RX'+token(prior['id'],16))
    plain_directory(predecessor)
    match(predecessor/'state',sha(b'committed\n'))
    result=('RXR1\n{id}\n{nonce}\nverified\n{manifest}\n'.format(**prior)).encode()
    req=('RX1\n{id}\n{nonce}\n{policy}\n{usb}\n{upg}\n'.format(usb=usb,**prior)).encode()
    for name,raw in [('result.txt',result),('host-confirmed.txt',result),('request.txt',req)]:
        match(predecessor/name,sha(raw))
    need(sha(image)==code)
    if record is not None:
        restore=root/('ZX300-RESTORE-'+record['journal']['id'])
        plain_directory(restore)
        match(restore/'stock-verification.json',record['verification_sha256'])
        tx=root/('ZX300-FIRST-'+ident)
        tx.mkdir()
        write_new(tx/'bootstrap.UPG',image)
        write_new(tx/'challenge',challenge.encode())
        flush(drive)
        match(tx/'bootstrap.UPG',code)
        match(tx/'challenge',sha(challenge.encode()))
    else:
        write_new(root/('ZX300-Remix.request.'+ident),tx_request)
        flush(drive)
        match(root/('ZX300-Remix.request.'+ident),sha(tx_request))
    need(volume(tool,usb,device=device,model=model)==selection)
    absent(root/'NW_WM_FW.UPG')


def launch(target,hashes,persist):
    check_tree(target,hashes)
    persist('sony-intent')
    exe=target/'SoftwareUpdateTool.exe'
    # Leave the protected work tree intact even after an ambiguous exit.
    child=subprocess.Popen([str(exe)],cwd=target)
    # A process exit (including a vendor timeout) cannot prove the outcome.
    # Record it for local troubleshooting and continue only through receipts.
    exit_code=child.wait() & 0xffffffff
    persist('awaiting-device',sony_exit=exit_code)


def acknowledge(tool,usb,ident,request,result,timeout=1200,upgrade_sha=None,*,device=None,model=MODEL):
    model_info(model)
    def current_volume():
        if device is None:
            return volume(tool,usb,model=model)
        if upgrade_sha is not None:
            return volume(tool,usb,device=device,model=model)
        info=first_volume(tool,pristine=False)
        if info['device_sha256']!=device or info['usb_serial_sha256']!=usb or info['model']!=model:
            raise IdentityChanged('回执设备与首装目标不一致，未确认安装。')
        return info['selection']

    class IdentityChanged(ValueError):
        pass

    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            selection=current_volume()
        except IdentityChanged:
            raise
        except (ValueError,OSError,InspectionError):
            time.sleep(2)
            continue
        drive,root,_=selection
        tx=root/('RX'+token(ident,16))
        if not (tx/'result.txt').exists():
            time.sleep(2)
            continue
        plain_directory(tx)
        match(tx/'state',sha(b'committed\n'))
        match(tx/'request.txt',sha(request))
        match(tx/'result.txt',sha(result))
        need(current_volume()==selection)
        root_upg=root/'NW_WM_FW.UPG'
        if upgrade_sha is not None:
            archived=tx/'completed-root.UPG'
            if root_upg.exists():
                absent(archived)
                match(root_upg,token(upgrade_sha))
                need(current_volume()==selection)
                root_upg.rename(archived)
                flush(drive)
            match(archived,upgrade_sha)
        absent(root_upg)
        ack=tx/'host-confirmed.txt'
        if not ack.exists():
            write_new(ack,result)
            flush(drive)
        match(ack,sha(result))
        return
    raise ValueError('尚未收到此次安装的完整回执。请保持设备连接，不要重新启动更新。')
