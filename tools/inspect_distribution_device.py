"""Read-only Windows USB inventory. Never grants installation admission.

Requires an explicit drive and the pinned local scsitool. No ADB, network,
firmware execution, root acquisition, player writes or report file creation.
Python 3.8-compatible; no claim of physical Windows 7 validation.
"""
import argparse
import contextlib
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import threading

SCSI_SHA='71893c46299d0465cad41c8dcd4fcf630e003e578648b32512760ef4a43e284a'
MODELS={'0x23000004':'NW-ZX300A','0x23000006':'NW-ZX300','0x23000007':'NW-ZX300'}
PROPERTIES=('model_id','serial_num')
MAX_TOOL_BYTES=16*1024*1024
MAX_COMMAND_BYTES=16384
MAX_ROOT_ENTRIES=4096
MAX_TRANSACTIONS=64
MAX_JSON_BYTES=65536
REPARSE=0x400
RECEIPT_MARKERS=('request.txt','result.txt','state','host-confirmed.txt','complete',
                 'prepared','failed-prewrite','rolled-back','receipt.json','journal.json',
                 'stage2-started','stage2-committed')
ROOT_MARKERS=('CFW','.wiliwili-zx300','.astrapod-zx300','ZX300-Remix-Backups',
              'ZX300-Remix-Bootstrap-Backup','ZX300_REMIX_DISABLE','.zx300-remix-setup-token','userdata','steps')
UPDATE_FILES=('NW_WM_FW.UPG','NW_WM_FW.UPG.remix-part','userdata.tar.gz')
ERROR_CODES=set(('explicit-drive-letter-required reparse-or-symlink-refused directory-required '
    'usb-tool-must-be-local usb-tool-unverified windows-required usb-tool-read-lock-failed '
    'usb-query-failed command-not-allowed usb-query-output-invalid direct-disk-volume-required '
    'volume-mapping-unavailable single-physical-target-unverified root-inventory-limit '
    'unsupported-root-entry-type update-marker-type-invalid transaction-marker-type-invalid '
    'transaction-inventory-limit receipt-marker-type-invalid request-marker-type-invalid '
    'target-or-markers-changed space-query-invalid report-size-limit').split())


class InspectionError(Exception):
    """Only fixed error codes may reach stdout; never subprocess/file content."""


def drive_letter(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z]:[\\/]?',value):
        raise InspectionError('explicit-drive-letter-required')
    return value[:2].upper()


def plain_stat(path):
    value=Path(path).lstat()
    if stat.S_ISLNK(value.st_mode) or getattr(value,'st_file_attributes',0)&REPARSE:
        raise InspectionError('reparse-or-symlink-refused')
    return value


def plain_directory(path):
    if not stat.S_ISDIR(plain_stat(path).st_mode):raise InspectionError('directory-required')


def checked_tool(path,drive):
    path=Path(os.path.abspath(str(path)))
    if path.drive.upper()==drive:raise InspectionError('usb-tool-must-be-local')
    for parent in path.parents:plain_directory(parent)
    before=plain_stat(path)
    if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=MAX_TOOL_BYTES:
        raise InspectionError('usb-tool-unverified')
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(65536),b''):digest.update(block)
    after=plain_stat(path)
    if digest.hexdigest()!=SCSI_SHA or (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns):
        raise InspectionError('usb-tool-unverified')
    return path


def kernel32():
    if sys.platform!='win32':raise InspectionError('windows-required')
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE]
    k.CreateFileW.restype=w.HANDLE
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    k.GetDriveTypeW.argtypes=[w.LPCWSTR];k.GetDriveTypeW.restype=w.UINT
    k.QueryDosDeviceW.argtypes=[w.LPCWSTR,w.LPWSTR,w.DWORD];k.QueryDosDeviceW.restype=w.DWORD
    k.DeviceIoControl.argtypes=[w.HANDLE,w.DWORD,w.LPVOID,w.DWORD,w.LPVOID,w.DWORD,ctypes.POINTER(w.DWORD),w.LPVOID]
    k.DeviceIoControl.restype=w.BOOL
    return k


@contextlib.contextmanager
def lock_tool(path):
    # Hold read sharing only: the admitted executable cannot be rewritten or
    # renamed while hashing/executing it. This does not change its ACL.
    k=kernel32();handle=k.CreateFileW(str(path),0x80000000,1,None,3,0,None)
    if handle==ctypes.c_void_p(-1).value:raise InspectionError('usb-tool-read-lock-failed')
    try:yield
    finally:k.CloseHandle(handle)


def bounded_run(argv,cwd):
    """Read at most 16 KiB from each pipe, without echoing child diagnostics."""
    try:
        proc=subprocess.Popen(argv,cwd=str(cwd),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except OSError:raise InspectionError('usb-query-failed') from None
    output=[bytearray(),bytearray()];failed=threading.Event()
    def drain(index,pipe):
        try:
            while True:
                block=pipe.read(4096)
                if not block:break
                if len(output[index])+len(block)>MAX_COMMAND_BYTES:
                    failed.set()
                    try:proc.kill()
                    except OSError:pass
                    break
                output[index].extend(block)
        except OSError:failed.set()
        finally:pipe.close()
    threads=[threading.Thread(target=drain,args=(i,pipe),daemon=True)
             for i,pipe in enumerate((proc.stdout,proc.stderr))]
    for thread in threads:thread.start()
    try:code=proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill();proc.wait(timeout=5);failed.set();code=-1
    for thread in threads:thread.join(timeout=5)
    if failed.is_set() or any(t.is_alive() for t in threads) or code:
        raise InspectionError('usb-query-failed')
    return bytes(output[0])


class ReadOnlyScsi:
    def __init__(self,path,drive,runner=bounded_run,locker=lock_tool):
        self.path=Path(os.path.abspath(str(path)));self.drive=drive_letter(drive)
        self.runner=runner;self.locker=locker

    def query(self,prop):
        if prop not in PROPERTIES:raise InspectionError('command-not-allowed')
        checked_tool(self.path,self.drive)
        with self.locker(self.path):
            checked_tool(self.path,self.drive)
            # No caller-supplied command, flags, property or shell fragment.
            raw=self.runner([str(self.path),'-c',self.drive,'get_dnk_prop',prop],self.path.parent)
            checked_tool(self.path,self.drive)
        if not isinstance(raw,bytes) or len(raw)>MAX_COMMAND_BYTES:raise InspectionError('usb-query-output-invalid')
        label='Model ID' if prop=='model_id' else 'Serial number'
        pattern=r'^'+label+r':[ \t]*'+(r'(0x[0-9a-fA-F]{8})' if prop=='model_id' else r'([A-Za-z0-9_-]{1,64})')+r'[ \t]*$'
        values=re.findall(pattern,raw.decode('ascii',errors='replace').replace('\r',''),re.M)
        if len(values)!=1:raise InspectionError('usb-query-output-invalid')
        return values[0].lower() if prop=='model_id' else values[0]

    def identity(self):
        model=self.query('model_id');serial=self.query('serial_num')
        return model,hashlib.sha256(serial.encode('ascii')).hexdigest()


class WindowsVolume:
    @staticmethod
    def _physical_extent(k,handle,removable):
        """Use the same volume handle throughout. Never infer extents from free space."""
        def query(code,size,allow_unsupported=False):
            data=ctypes.create_string_buffer(size)
            received=ctypes.c_uint32()
            ok=k.DeviceIoControl(handle,code,None,0,ctypes.byref(data),size,ctypes.byref(received),None)
            if not ok:
                error=ctypes.get_last_error()
                if error in (21,1112,1167):
                    raise InspectionError('volume-mapping-unavailable')
                # Some removable-disk drivers lack the volume manager control.
                # ERROR_MORE_DATA (a spanned volume) must never use this fallback.
                if allow_unsupported and error in (1,50,87) and not received.value:
                    return None
            if not ok or received.value!=size:
                raise InspectionError('single-physical-target-unverified')
            return data.raw

        # Native Win32 and Win64 both align LARGE_INTEGER on eight bytes.
        extent=query(0x00560000,32,removable)  # IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS
        if extent is not None:
            count,disk,offset,length=struct.unpack('<I4xI4xqq',extent)
            if count!=1:
                raise InspectionError('single-physical-target-unverified')
        else:
            # IOCTL_STORAGE_GET_DEVICE_NUMBER and IOCTL_DISK_GET_PARTITION_INFO_EX
            # independently identify the disk and partition. The installer also
            # requires this disk number to match the Sony parent and LUN 0.
            kind,disk,partition=struct.unpack('<III',query(0x002d1080,12))
            style,offset,length,index=struct.unpack_from('<I4xqqI',query(0x00070048,144))
            if kind!=7 or partition==0xffffffff or partition!=index or style not in (0,1,2):
                raise InspectionError('single-physical-target-unverified')
        if disk==0xffffffff or offset<0 or length<=0 or offset+length>2**63-1:
            raise InspectionError('single-physical-target-unverified')
        return disk,offset,length

    def mapping(self,drive):
        k=kernel32();root=Path(drive+'\\');plain_directory(root)
        drive_type=k.GetDriveTypeW(str(root))
        if drive_type not in (2,3):raise InspectionError('direct-disk-volume-required')
        target=ctypes.create_unicode_buffer(512)
        count=k.QueryDosDeviceW(drive,target,len(target))
        paths=[p for p in target[:count].split('\0') if p] if count else []
        if len(paths)!=1 or not re.fullmatch(r'\\Device\\HarddiskVolume[0-9]+',paths[0]):
            raise InspectionError('direct-disk-volume-required')
        # FILE_ANY_ACCESS query on an access=0 handle: no disk reads/writes,
        # mount, lock, eject, flush or mode changes. Refuse spanned volumes.
        handle=k.CreateFileW('\\\\.\\'+drive,0,3,None,3,0,None)
        if handle in (None,ctypes.c_void_p(-1).value):raise InspectionError('volume-mapping-unavailable')
        try:
            extent=self._physical_extent(k,handle,drive_type==2)
        finally:k.CloseHandle(handle)
        return {'root':root,'signature':(paths[0],*extent)}

    def space(self,root):
        usage=shutil.disk_usage(root)
        return {'total_bytes':usage.total,'free_bytes':usage.free}


def transaction_kind(name):
    for pattern,kind in ((r'RX[0-9a-f]{16}','native'),(r'ZX300-FW-[0-9a-f]{16}','firmware'),
                         (r'ZX300-FIRST-[0-9a-f]{16}','first'),(r'RemixDev-[0-9a-f]{16}','staging'),
                         (r'\.zx300-remix-(?:stage|rollback)-[0-9a-f]{16}','application-stage')):
        if re.fullmatch(pattern,name,re.I):return kind
    return None


def root_inventory(root):
    plain_directory(root);markers=[];updates=[];transactions=[];unrecognized=0;music=False
    with os.scandir(root) as entries:
        for index,entry in enumerate(entries):
            if index>=MAX_ROOT_ENTRIES:raise InspectionError('root-inventory-limit')
            info=plain_stat(Path(root)/entry.name);is_dir=stat.S_ISDIR(info.st_mode);is_file=stat.S_ISREG(info.st_mode)
            if not is_dir and not is_file:raise InspectionError('unsupported-root-entry-type')
            name=entry.name;kind=transaction_kind(name);lower=name.lower()
            marker=next((n for n in ROOT_MARKERS if n.lower()==lower),None)
            update=next((n for n in UPDATE_FILES if n.lower()==lower),None)
            if name.upper()=='MUSIC':music=is_dir
            if marker:markers.append({'name':marker,'type':'directory' if is_dir else 'file'})
            elif update:
                if not is_file:raise InspectionError('update-marker-type-invalid')
                updates.append({'name':update,'size_bytes':info.st_size,'contents_read':False})
            elif kind:
                if not is_dir:raise InspectionError('transaction-marker-type-invalid')
                if len(transactions)>=MAX_TRANSACTIONS:raise InspectionError('transaction-inventory-limit')
                present=[]
                for known in RECEIPT_MARKERS:
                    try:receipt=plain_stat(Path(root)/name/known)
                    except FileNotFoundError:continue
                    if not stat.S_ISREG(receipt.st_mode):raise InspectionError('receipt-marker-type-invalid')
                    present.append(known)
                plain_directory(Path(root)/name)
                transactions.append({'name':name,'kind':kind,'receipt_markers_present':present,'receipts_validated':False})
            elif lower=='zx300-remix.request' or re.fullmatch(r'ZX300-Remix\.request\.[0-9a-f]{16}',name,re.I):
                if not is_file:raise InspectionError('request-marker-type-invalid')
                markers.append({'name':name,'type':'file'})
            elif lower.startswith(('rx','zx300-','.zx300-','remixdev-')):
                unrecognized+=1 # Never expose arbitrary filenames in a report.
    plain_directory(root)
    return {'music_directory_present':music,'markers':sorted(markers,key=lambda r:r['name']),
            'update_files':sorted(updates,key=lambda r:r['name']),
            'transactions':sorted(transactions,key=lambda r:r['name']),
            'unrecognized_install_markers':unrecognized}


def inspect_device(drive,tool,volume=None,runner=bounded_run,locker=lock_tool):
    drive=drive_letter(drive);volume=volume or WindowsVolume()
    first=volume.mapping(drive);scsi=ReadOnlyScsi(tool,drive,runner,locker)
    model,serial_hash=scsi.identity();inventory=root_inventory(first['root']);space=volume.space(first['root'])
    last=volume.mapping(drive)
    if first!=last or scsi.identity()!=(model,serial_hash) or root_inventory(first['root'])!=inventory:
        raise InspectionError('target-or-markers-changed')
    if not all(type(space[k]) is int and 0<=space[k]<=2**63-1 for k in ('total_bytes','free_bytes')) or space['free_bytes']>space['total_bytes']:
        raise InspectionError('space-query-invalid')
    marked=bool(inventory['markers'] or inventory['update_files'] or inventory['transactions'] or inventory['unrecognized_install_markers'])
    classification='installation-markers-present' if marked else 'stock-possible'
    if model not in MODELS or not inventory['music_directory_present']:classification='unknown'
    return {'schema':1,'purpose':'read-only-distribution-inventory','drive':drive,
        'model_id':model,'product':MODELS.get(model),'recognized_model':model in MODELS,
        'usb_serial_sha256':serial_hash,'raw_serial_stored':False,'tool_sha256':SCSI_SHA,
        'firmware_version':{'value':None,'status':'unknown','reason':'no-reviewed-read-only-query'},
        'classification':classification,'clean_stock_verified':False,'installation_authorized':False,
        'install_plan_created':False,'device_writes':False,'physical_target_count':1,
        'other_volumes_enumerated':False,'internal_storage_verified':False,'space':space,'visible_inventory':inventory,
        'limitations':['Model recognition is not firmware or installation admission.',
            'No normal/recovery interfaces, receipt contents or original backups were read.',
            'No markers only means stock-possible, not verified clean stock.'],
        'next_steps':['Review this local report and confirm the selected volume is internal storage.',
            'Preserve existing updates, transactions, backups and personal data.',
            'Do not enable ADB, install a bootstrap or flash to complete this inventory.']}


def json_result(result):
    encoded=json.dumps(result,ensure_ascii=True,sort_keys=True,separators=(',',':'))
    if len(encoded.encode('ascii'))>MAX_JSON_BYTES:raise InspectionError('report-size-limit')
    return encoded


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--drive',required=True,help='Explicit player volume, for example E:; never auto-selects')
    parser.add_argument('--scsitool',required=True,type=Path,help='Pinned scsitool on the local computer')
    args=parser.parse_args(argv)
    try:
        result=inspect_device(args.drive,args.scsitool);print(json_result(result));return 0
    except InspectionError as error:
        # Codes are authored here, never command output, filenames or serials.
        code=str(error) if str(error) in ERROR_CODES else 'inspection-unavailable'
        print(json_result({'schema':1,'status':'refused','reason':code,'device_writes':False,
                           'installation_authorized':False,'install_plan_created':False}));return 2
    except Exception:
        print('{"schema":1,"status":"refused","reason":"inspection-unavailable","device_writes":false,"installation_authorized":false,"install_plan_created":false}')
        return 2


if __name__=='__main__':sys.exit(main())
