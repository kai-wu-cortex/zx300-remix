"""Small build-time PE import audit; never loads or executes the inspected file."""
from pathlib import Path
import struct

WIN32_DLLS={'kernel32.dll','user32.dll','gdi32.dll','comctl32.dll','shell32.dll','advapi32.dll'}

def inspect(path):
    data=Path(path).read_bytes()
    def u16(offset):return struct.unpack_from('<H',data,offset)[0]
    def u32(offset):return struct.unpack_from('<I',data,offset)[0]
    if data[:2]!=b'MZ':raise ValueError('Not a PE file')
    pe=u32(0x3c)
    if data[pe:pe+4]!=b'PE\0\0' or u16(pe+4)!=0x14c:raise ValueError('Expected native x86 PE')
    opt=pe+24
    if u16(opt)!=0x10b:raise ValueError('Expected PE32')
    sections=opt+u16(pe+20)
    def offset(rva):
        for i in range(u16(pe+6)):
            pos=sections+40*i;virtual=u32(pos+12);rawsize=u32(pos+16);raw=u32(pos+20)
            if virtual<=rva<virtual+rawsize:
                value=raw+rva-virtual
                if value>=len(data):break
                return value
        raise ValueError('Unmapped PE import address')
    imports=[];rva=u32(opt+104)
    if rva:
        pos=offset(rva)
        for _ in range(128):
            if not any(data[pos:pos+20]):break
            name=offset(u32(pos+12));end=data.index(b'\0',name,name+256)
            imports.append(data[name:end].decode('ascii').lower());pos+=20
        else:raise ValueError('Unbounded PE import directory')
    return dict(machine='x86',subsystem=u16(opt+68),subsystem_version=[u16(opt+48),u16(opt+50)],
                clr=u32(opt+96+14*8)!=0,delay_imports=u32(opt+96+13*8)!=0,imports=sorted(imports))

def check(path):
    result=inspect(path)
    if result['clr'] or result['delay_imports'] or result['subsystem']!=2 or result['subsystem_version']!=[6,1]:
        raise ValueError('Unexpected Windows execution contract')
    if not result['imports'] or set(result['imports'])-WIN32_DLLS:
        raise ValueError('Non-system runtime dependency: '+repr(result['imports']))
    return result
