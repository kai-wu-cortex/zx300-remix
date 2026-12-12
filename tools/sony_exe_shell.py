"""Bounded Sony ZX300 2.02 SFX codec. Never runs an updater or accesses USB.

The original executable stub is reused byte-for-byte except the PE checksum and
certificate directory: modified packages cannot retain Sony's Authenticode.
Source executables and extracted Sony components are not distributed here.
"""
import hashlib
import re
import struct

SOURCE_SHA256='c8a533db5d3638407e93446f5702f2e1b641db05dd68790a76d2a05aa16a1c66'
SOURCE_SIZE=119173704
STUB_SIZE=475136
MARKER='!!!53AAED7C-68E7-413C-A5FD-D9F76477D66A'
CAB_NAME='E8FF0748-2339-49f9-9A79-824D7561736C.cab'
MAX_SIZE=600*1024**2
XOR=bytes(x^255 for x in range(256))

def reference(raw):
    if len(raw)!=SOURCE_SIZE or hashlib.sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Official Sony 2.02 reference hash mismatch')
    return parse(raw)

def cab_check(data):
    if not 36<=len(data)<=MAX_SIZE-STUB_SIZE or data[:4]!=b'MSCF' or struct.unpack_from('<I',data,8)[0]!=len(data):
        raise ValueError('Invalid CAB header/size')

def pe_fields(raw):
    if len(raw)<STUB_SIZE or raw[:2]!=b'MZ':raise ValueError('Invalid PE stub')
    pos=struct.unpack_from('<I',raw,60)[0]
    if pos+160>STUB_SIZE or raw[pos:pos+4]!=b'PE\0\0':raise ValueError('Invalid PE header')
    opt=pos+24
    if struct.unpack_from('<H',raw,opt)[0]!=0x10b:raise ValueError('Expected PE32')
    return opt+64,opt+96+4*8

def parse(raw):
    if not isinstance(raw,bytes) or not STUB_SIZE+100<=len(raw)<=MAX_SIZE:raise ValueError('Invalid SFX size')
    checksum,security=pe_fields(raw)
    cert_offset,cert_size=struct.unpack_from('<II',raw,security)
    pos=STUB_SIZE+28
    length,count=struct.unpack_from('<II',raw,pos);pos+=8
    if length!=len(MARKER) or count!=2:raise ValueError('Unsupported SFX table')
    if raw[pos:pos+length*2]!=MARKER.encode('utf-16le'):raise ValueError('SFX marker mismatch')
    pos+=length*2
    entries=[]
    for expected in ('Settings.ini',CAB_NAME):
        if pos+8>len(raw):raise ValueError('Truncated SFX table')
        length,size=struct.unpack_from('<II',raw,pos);pos+=8
        if not 1<=length<=128 or not 0<size<MAX_SIZE or pos+length*2+8>len(raw):raise ValueError('Invalid table bounds')
        try:name=raw[pos:pos+length*2].decode('utf-16le')
        except UnicodeError as e:raise ValueError('Invalid table filename') from e
        pos+=length*2
        stamp=raw[pos:pos+8];pos+=8
        if name!=expected:raise ValueError('Unexpected SFX member')
        if name=='Settings.ini' and size>1024**2:raise ValueError('Oversized settings')
        entries.append(dict(name=name,size=size,stamp=stamp))
    values=[]
    for entry in entries:
        end=pos+entry['size']
        if end>len(raw):raise ValueError('Truncated SFX payload')
        values.append(raw[pos:end]);pos=end
    if cert_size:
        if cert_offset!=(pos+7)//8*8 or cert_offset+cert_size!=len(raw) or any(raw[pos:cert_offset]):
            raise ValueError('Unexpected SFX trailer')
        if cert_size<8:raise ValueError('Truncated certificate')
        n,version,kind=struct.unpack_from('<IHH',raw,cert_offset)
        if n>cert_size or n<8 or version!=0x200 or kind!=2:raise ValueError('Malformed certificate')
    elif cert_offset or pos!=len(raw):raise ValueError('Unindexed trailing data')
    cab=values[1].translate(XOR);cab_check(cab)
    return dict(settings=values[0],cab=cab,entries=entries,certificate_bytes=cert_size,
                checksum_offset=checksum,security_offset=security)

def repack(source,settings,cab):
    original=parse(source);cab_check(cab)
    if not isinstance(settings,bytes) or not 0<len(settings)<=1024**2:raise ValueError('Invalid settings')
    prefix=bytearray(source[:STUB_SIZE])
    struct.pack_into('<I',prefix,original['checksum_offset'],0)
    struct.pack_into('<II',prefix,original['security_offset'],0,0)
    table=source[STUB_SIZE:STUB_SIZE+28]+struct.pack('<II',len(MARKER),2)+MARKER.encode('utf-16le')
    for entry,data in zip(original['entries'],(settings,cab)):
        name=entry['name'];table+=struct.pack('<II',len(name),len(data))+name.encode('utf-16le')+entry['stamp']
    result=bytes(prefix)+table+settings+cab.translate(XOR)
    check=parse(result)
    if check['cab']!=cab or check['settings']!=settings:raise ValueError('SFX roundtrip mismatch')
    return result
