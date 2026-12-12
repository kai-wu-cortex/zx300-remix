"""Small build-time PE import audit; never loads or executes the inspected file."""
from pathlib import Path
import struct

WIN32_DLLS={'kernel32.dll','user32.dll','gdi32.dll','comctl32.dll','shell32.dll','advapi32.dll'}

# Audited imports for our own freestanding PE32 binaries. A new API needs
# review even when its DLL has been present since XP.
BASELINE={
    'kernel32.dll': '''CloseHandle CreateDirectoryW CreateFileW CreatePipe CreateProcessW
        CreateThread ExitProcess FindClose FindFirstFileW FindNextFileW FindResourceW FlushFileBuffers FreeLibrary GetCommandLineW
        GetDiskFreeSpaceExW GetDiskFreeSpaceW GetExitCodeProcess GetFileAttributesW
        GetFileSizeEx GetLastError GetLogicalDrives GetModuleFileNameW GetModuleHandleW
        GetNativeSystemInfo GetProcAddress GetProcessHeap GetStdHandle GetSystemDirectoryW
        GetTempPathW GetTickCount GetVersionExW GetVolumeInformationW GetVolumePathNameW HeapAlloc
        HeapFree LoadLibraryExW LoadResource LocalFree LockResource MoveFileW PeekNamedPipe ReadFile
        SetHandleInformation SizeofResource Sleep TerminateProcess WaitForSingleObject
        WideCharToMultiByte WriteFile''',
    'advapi32.dll': '''CreateWellKnownSid CryptAcquireContextW CryptCreateHash CryptDestroyHash
        CryptGenRandom CryptGetHashParam CryptHashData CryptReleaseContext GetNamedSecurityInfoW
        GetSecurityDescriptorDacl SetEntriesInAclW SetNamedSecurityInfoW''',
    'user32.dll': '''CreateWindowExW DefWindowProcW DestroyWindow DispatchMessageW EnableWindow
        GetMessageW GetSysColor GetSysColorBrush IsDialogMessageW LoadCursorW MessageBoxW
        PostMessageW PostQuitMessage RegisterClassW SendMessageW SetProcessDPIAware
        SetWindowTextW ShowWindow TranslateMessage UpdateWindow''',
    'shell32.dll':'CommandLineToArgvW IsUserAnAdmin SHGetFolderPathW ShellExecuteW',
    'comctl32.dll':'InitCommonControlsEx',
    'gdi32.dll':'CreateFontW DeleteObject SetBkMode SetTextColor',
}

def check_symbols(symbols):
    for dll,names in symbols.items():
        unknown=set(names)-set(BASELINE.get(dll,'').split())
        if unknown:raise ValueError(f'Unreviewed Windows 7 import in {dll}: {sorted(unknown)}')

def inspect(path):
    """Read only mapped PE sections. Do not load DLLs or scan the UPG overlay."""
    try:
        with Path(path).open('rb') as stream:
            return _inspect(stream.read(8*1024*1024))
    except (struct.error,IndexError,UnicodeDecodeError) as exc:
        raise ValueError('Truncated or malformed PE') from exc

def _inspect(data):
    def u16(offset):return struct.unpack_from('<H',data,offset)[0]
    def u32(offset):return struct.unpack_from('<I',data,offset)[0]
    if data[:2]!=b'MZ':raise ValueError('Not a PE file')
    pe=u32(0x3c)
    if data[pe:pe+4]!=b'PE\0\0' or u16(pe+4)!=0x14c:raise ValueError('Expected native x86 PE')
    opt=pe+24
    if u16(opt)!=0x10b or u16(pe+20)<224 or u32(opt+92)<15:raise ValueError('Expected PE32')
    sections=opt+u16(pe+20)
    if not 1<=u16(pe+6)<=96:raise ValueError('Invalid section count')
    def offset(rva,size):
        for i in range(u16(pe+6)):
            pos=sections+40*i;virtual=u32(pos+12);rawsize=u32(pos+16);raw=u32(pos+20)
            if virtual<=rva and rva+size<=virtual+rawsize:
                value=raw+rva-virtual
                if value+size<=len(data):return value
        raise ValueError('Unmapped or oversized PE import address')
    def string(rva):
        pos=offset(rva,1)
        end=data.index(b'\0',pos,pos+512)
        offset(rva,end-pos+1)
        return data[pos:end].decode('ascii')
    def table(index,step):
        rva=u32(opt+96+index*8);size=u32(opt+100+index*8)
        if not rva and not size:return {}
        symbols={}
        for i in range(min(size//step,128)):
            pos=offset(rva+i*step,step)
            if not any(data[pos:pos+step]):return {k:sorted(v) for k,v in sorted(symbols.items())}
            if index==1:
                name=u32(pos+12);thunk=u32(pos) or u32(pos+16);base=0
            else:
                if u32(pos) not in (0,1):raise ValueError('Invalid delay import flags')
                base=0 if u32(pos) else u32(opt+28)
                name=u32(pos+4)-base;thunk=u32(pos+16)-base
            dll=string(name).lower()
            if not dll or any(c in dll for c in '/\\:'):raise ValueError('Invalid DLL name')
            bucket=symbols.setdefault(dll,set())
            for j in range(4096):
                entry=u32(offset(thunk+j*4,4))
                if not entry:break
                bucket.add('#'+str(entry&65535) if entry&0x80000000 else string(entry-base+2))
            else:raise ValueError('Unbounded import thunk')
            if not j:raise ValueError('Empty import table')
        raise ValueError('Unbounded PE import directory')
    imports=table(1,20);delayed=table(13,32)
    return dict(machine='x86',subsystem=u16(opt+68),subsystem_version=[u16(opt+48),u16(opt+50)],
                clr=u32(opt+96+14*8)!=0,delay_imports=bool(delayed),imports=sorted(imports),
                symbols=imports,delayed_symbols=delayed)

def check(path):
    result=inspect(path)
    if result['clr'] or result['delay_imports'] or result['subsystem']!=2 or result['subsystem_version']!=[6,1]:
        raise ValueError('Unexpected Windows execution contract')
    if not result['imports'] or set(result['imports'])-WIN32_DLLS:
        raise ValueError('Non-system runtime dependency: '+repr(result['imports']))
    check_symbols(result['symbols'])
    return result
