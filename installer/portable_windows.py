"""Presentation and USB transport. Only Sony's original UI activates updates."""
import contextlib
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import subprocess
import threading
import time

from first_install.archive import file_sha
from inspect_distribution_device import (ReadOnlyScsi, WindowsVolume, kernel32,
                                         plain_directory, plain_stat, InspectionError)
from portable_contract import MODEL, need, token, sha
from portable_package import check_tree, write_new


def message(body, flags=0x40):
    return c.windll.user32.MessageBoxW(None,body,'ZX300 Remix  ·  Sony 2.02',flags | 0x10000)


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


def volume(tool,usb):
    k=kernel32()
    mask=k.GetLogicalDrives()
    candidates=[]
    windows=WindowsVolume()
    for n in range(26):
        if not mask & (1<<n):
            continue
        drive=chr(n+65)+':'
        if k.GetDriveTypeW(drive+'\\') != 2:
            continue
        root=Path(drive+'\\')
        if not (root/'MUSIC').is_dir():
            continue
        before=windows.mapping(drive)
        plain_directory(root/'MUSIC')
        # An SD card is distinct from the Sony internal drive.
        if not any(root.glob('RX*')):
            continue
        model,actual=ReadOnlyScsi(tool,drive).identity()
        need(model==MODEL and actual==usb,'USB 机型或设备身份有变化，请检查连接。')
        need(windows.mapping(drive)==before)
        candidates.append((drive,root,before['signature']))
    need(len(candidates)==1,'未找到唯一的 WALKMAN 内部存储。请在播放器开启 USB 大容量存储。')
    return candidates[0]


def wait_volume(tool,usb,timeout=120):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            return volume(tool,usb)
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


def publish(tool,usb,selection,prior,code,ident,challenge,image,tx_request,record,required):
    """Stage once on the re-identified internal drive and flush before launch."""
    token(ident,16)
    token(challenge)
    drive,root,_=selection
    need(volume(tool,usb)==selection)
    need(WindowsVolume().space(root)['free_bytes']>=required,'存储空间已发生变化，不能继续')
    for name in ('NW_WM_FW.UPG','NW_WM_FW.UPG.remix-part','CFW','ZX300_REMIX_DISABLE',
                 'userdata.tar.gz','userdata','steps','RX'+ident,'ZX300-Remix.request.'+ident,
                 'ZX300-FIRST-'+ident):
        absent(root/name)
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
    need(volume(tool,usb)==selection)
    absent(root/'NW_WM_FW.UPG')


def launch(target,hashes,persist):
    check_tree(target,hashes)
    persist('sony-intent')
    exe=target/'SoftwareUpdateTool.exe'
    # Leave the protected work tree intact even after an ambiguous exit.
    child=subprocess.Popen([str(exe)],cwd=target)
    child.wait()
    persist('awaiting-device')


def acknowledge(tool,usb,ident,request,result,timeout=600,upgrade_sha=None):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            selection=volume(tool,usb)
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
        need(volume(tool,usb)==selection)
        root_upg=root/'NW_WM_FW.UPG'
        if upgrade_sha is not None:
            archived=tx/'completed-root.UPG'
            if root_upg.exists():
                absent(archived)
                match(root_upg,token(upgrade_sha))
                need(volume(tool,usb)==selection)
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
