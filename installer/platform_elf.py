"""Bounded ELF32 ARM dynamic metadata for the one Qt platform artifact."""
import re
import struct

ENTRYPOINTS=('qt_plugin_instance','qt_plugin_query_metadata')


def need(ok,message='Malformed platform ELF'):
    if not ok:raise ValueError(message)


def soname(name):
    need(type(name) is str and len(name)<=128 and '..' not in name and
         re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_+.-]*\.so(?:\.[0-9]+)*',name),
         'Unsafe runtime library basename')
    return name


def inspect(data):
    need(type(data) is bytes and 52<len(data)<32*1024**2)
    h=struct.unpack_from('<16sHHIIIIIHHHHHH',data)
    ident,kind,machine,version,_,phoff,shoff,flags,ehsize,phsize,phnum,shsize,shnum,shstr=h
    need(ident[:7]==b'\x7fELF\x01\x01\x01' and kind==3 and machine==40 and version==1 and ehsize==52)
    need(flags&0xff000000==0x05000000 and flags&0x400 and not flags&0x200,'Expected ARM EABI5 hard float')
    need(phsize==32 and 0<phnum<=1024 and shsize==40 and 0<shnum<=4096 and shstr<shnum)
    def region(offset,size):
        need(type(offset) is int and type(size) is int and offset>=0 and size>=0 and offset<=len(data) and size<=len(data)-offset)
        return data[offset:offset+size]
    region(phoff,phsize*phnum);region(shoff,shsize*shnum)
    loads=[];dynamic_segments=[]
    for n in range(phnum):
        typ,off,address,_,filesz,memsz,_,_=struct.unpack_from('<IIIIIIII',data,phoff+n*32)
        need(filesz<=memsz);region(off,filesz)
        if typ==1:loads.append((address,off,filesz))
        if typ==2:dynamic_segments.append((off,filesz))
    need(loads and len(dynamic_segments)==1,'Expected one linked shared-object dynamic segment')
    def mapped(address,size):
        matches=[off+address-start for start,off,length in loads if address>=start and address-start<=length and size<=length-(address-start)]
        need(len(matches)==1,'Ambiguous or unmapped dynamic metadata')
        return matches[0]
    sections=[struct.unpack_from('<IIIIIIIIII',data,shoff+n*40) for n in range(shnum)]
    for s in sections:
        if s[1]!=8:region(s[4],s[5])
    def strings(section):
        link=section[6];need(0<link<shnum and sections[link][1]==3)
        table=region(sections[link][4],sections[link][5]);need(table and table[0]==0)
        def get(offset):
            need(0<offset<len(table));end=table.find(b'\0',offset)
            need(end>=offset and end-offset<=256)
            try:return table[offset:end].decode('ascii')
            except UnicodeDecodeError:raise ValueError('Non-ASCII platform ELF name') from None
        return get
    dynamic=[s for s in sections if s[1]==6];symbols=[s for s in sections if s[1]==11]
    need(len(dynamic)==1 and len(symbols)==1,'Require dynamic table and dynamic symbol table')
    s=dynamic[0];need(s[9]==8 and s[5]%8==0 and 0<s[5]//8<=4096)
    need(dynamic_segments[0]==(s[4],s[5]) and mapped(s[3],s[5])==s[4])
    get=strings(s);needed=[];ended=False;object_name=None;tables={}
    for off in range(s[4],s[4]+s[5],8):
        tag,value=struct.unpack_from('<II',data,off)
        if ended:need(tag==0);continue
        if tag==0:ended=True
        elif tag==1:needed.append(soname(get(value)))
        elif tag==14:
            need(object_name is None);object_name=soname(get(value))
        elif tag in (5,6,10,11):
            need(tag not in tables);tables[tag]=value
    need(ended and needed and len(needed)==len(set(needed)))
    need(object_name in (None,'libqeglfs.so'),'Wrong Qt platform library role')
    s=symbols[0];need(s[9]==16 and s[5]%16==0 and 0<s[5]//16<=200000)
    need(s[6]==dynamic[0][6] and set(tables)=={5,6,10,11} and tables[11]==16)
    string_section=sections[s[6]]
    need(tables[5]==string_section[3] and tables[10]==string_section[5] and
         mapped(tables[5],tables[10])==string_section[4] and tables[6]==s[3] and
         mapped(tables[6],s[5])==s[4] and s[2]&2 and string_section[2]&2,
         'Dynamic entry points must come from the runtime-selected tables')
    get=strings(s);exports=[]
    for off in range(s[4],s[4]+s[5],16):
        name,_,_,info,other,index=struct.unpack_from('<IIIBBH',data,off)
        if name:
            text=get(name)
            if text in ENTRYPOINTS and info>>4 in (1,2) and info&15==2 and other&3==0 and index!=0:
                need(index<shnum or index==0xfff1);exports.append(text)
    need(sorted(exports)==list(ENTRYPOINTS),'Qt entry points must be defined exported dynamic functions')
    return dict(bits=32,endian='little',machine='ARM',type='DYN',eabi=5,hard_float=True,
                needed=sorted(needed),exported_entrypoints=sorted(exports))
