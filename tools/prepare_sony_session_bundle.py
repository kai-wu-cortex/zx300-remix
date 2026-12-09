#!/usr/bin/env python3
"""Prepare a local candidate playlist; never deploy, index, or play it.

Reads Remix's completed offline cache contract. Bounded 64 KiB copies retain
original encoded audio. Codec detection checks headers, NOT whole-file decoding
or Sony support. No credentials, URLs, extracted firmware, or pairing data are
copied. Existing destinations (including unfinished transactions) are refused.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat

MAX_AUDIO=512*1024*1024
BLOCK=65536
QUALITIES={'standard','exhigh','lossless','hires','jyeffect','sky','jymaster','vivid'}

def stamp(st):
    # Windows pathname stat and handle stat may expose different ctime values
    # (creation versus metadata-change time). Identity, size and mtime agree;
    # use those plus independent staged-byte hashing and sidecar revalidation.
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)

def regular(path,limit):
    before=path.lstat()
    if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=limit:
        raise ValueError('invalid regular cache file')
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0))
    if stamp(os.fstat(fd))!=stamp(before):
        os.close(fd);raise ValueError('cache file replaced during open')
    return os.fdopen(fd,'rb')

def small(path,limit):
    with regular(path,limit) as f:
        data=f.read(limit+1)
    if len(data)>limit:raise ValueError('cache sidecar grew')
    return data

def codec(f):
    f.seek(0);header=f.read(42)
    if header.startswith(b'fLaC'):
        if len(header)!=42 or header[4]&127 or header[5:8]!=b'\0\0\x22':
            raise ValueError('invalid FLAC STREAMINFO')
        info=int.from_bytes(header[18:26],'big')
        rate=info>>44;channels=((info>>41)&7)+1;bits=((info>>36)&31)+1
        if not rate or bits<4 or not info&((1<<36)-1):
            raise ValueError('FLAC lacks complete-file sample count')
        return {'codec':'flac','sample_rate':rate,'channels':channels,'bits_per_sample':bits}
    position=0
    if header.startswith(b'ID3'):
        if len(header)<10 or header[3] not in (2,3,4) or any(v&128 for v in header[6:10]):
            raise ValueError('invalid ID3 header')
        position=10+sum(v<<(7*(3-i)) for i,v in enumerate(header[6:10]))
        if header[3]==4 and header[5]&16:position+=10
        if position>4*1024*1024:raise ValueError('ID3 tag exceeds inspection bound')
    first=None
    # Layer III with three consecutive frame boundaries; an ID3 prefix alone
    # cannot turn HTML/errors or another codec into an MP3 candidate.
    for _ in range(3):
        f.seek(position);h=f.read(4)
        if len(h)!=4:raise ValueError('missing MP3 frames')
        n=int.from_bytes(h,'big');version=(n>>19)&3;layer=(n>>17)&3
        bitrate_index=(n>>12)&15;rate_index=(n>>10)&3
        if n>>21!=0x7ff or version==1 or layer!=1 or bitrate_index in (0,15) or rate_index==3:
            raise ValueError('unsupported or invalid audio encoding')
        rates=(44100,48000,32000)
        rate=rates[rate_index]//(1 if version==3 else 2 if version==2 else 4)
        kbps=((0,32,40,48,56,64,80,96,112,128,160,192,224,256,320) if version==3
              else (0,8,16,24,32,40,48,56,64,80,96,112,128,144,160))[bitrate_index]
        channels=1 if (n>>6)&3==3 else 2
        current={'codec':'mp3','sample_rate':rate,'channels':channels}
        if first and first!=current:raise ValueError('inconsistent MP3 frame headers')
        first=current
        position+=(144000 if version==3 else 72000)*kbps//rate+((n>>9)&1)
        if position>os.fstat(f.fileno()).st_size:raise ValueError('truncated MP3 frame')
    return first

def inspect(cache,id):
    meta=small(cache/(id+'.json'),4095)
    data=json.loads(meta)
    if not isinstance(data,dict) or data.get('id')!=id or type(data.get('bytes')) is not int:
        raise ValueError('cache metadata identity/size mismatch')
    progress=small(cache/(id+'.mp3.state'),128)
    fields=progress.decode('ascii').split()
    if len(fields)!=3 or any(not x.isdecimal() for x in fields):raise ValueError('invalid cache completion state')
    received,total,status=map(int,fields)
    source=cache/(id+'.mp3')
    with regular(source,MAX_AUDIO) as f:
        before=os.fstat(f.fileno())
        if status!=1 or received!=total or total!=before.st_size or total!=data['bytes']:
            raise ValueError('cache not complete')
        info=codec(f)
    quality=data.get('quality',{})
    requested=quality.get('requested') if isinstance(quality,dict) else None
    return {'source':source,'stamp':stamp(before),'sidecars':(meta,progress),'id':id,
            'bytes':total,'info':info,'requested':requested if requested in QUALITIES else None}

def copy_audio(source,destination):
    digest=hashlib.sha256();copied=0
    with regular(source,MAX_AUDIO) as src, destination.open('xb') as out:
        before=stamp(os.fstat(src.fileno()))
        while True:
            block=src.read(BLOCK)
            if not block:break
            copied+=len(block)
            if copied>MAX_AUDIO:raise ValueError('audio grew beyond size limit')
            out.write(block);digest.update(block)
        out.flush();os.fsync(out.fileno())
        if stamp(os.fstat(src.fileno()))!=before or copied!=before[2]:
            raise ValueError('audio changed while copying')
    return digest.hexdigest()

def write_record(destination,report):
    temporary=destination/'manifest.next'
    with temporary.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(temporary,destination/'manifest.json')

def prepare(cache,ids,destination):
    cache=Path(cache);destination=Path(destination)
    if destination.exists() or destination.is_symlink():raise FileExistsError('destination already exists; do not clear old transactions')
    if not 1<=len(ids)<=128 or any(not isinstance(x,str) or not re.fullmatch(r'[0-9]{1,18}',x) for x in ids):
        raise ValueError('expected 1..128 numeric cache identifiers')
    if not stat.S_ISDIR(cache.lstat().st_mode):raise ValueError('cache directory cannot be a symlink')
    records={id:inspect(cache,id) for id in dict.fromkeys(ids)}
    if shutil.disk_usage(destination.parent).free<sum(r['bytes'] for r in records.values())+1048576:
        raise ValueError('insufficient staging space')
    destination.mkdir()  # Atomic reservation; never reuse an earlier directory.
    report={'schema':1,'phase':'preparing','runtime_ready':False,'queue':[],
            'validation':'completion sidecars, codec headers and copy SHA256; not a decode test',
            'requires':['device admission','normal Sony library indexing','original queue selection','runtime playback verification']}
    write_record(destination,report)
    try:
        staged={}
        for id,r in records.items():
            relative=id+'.'+r['info']['codec']
            digest=copy_audio(r['source'],destination/relative)
            after=inspect(cache,id)
            if after['stamp']!=r['stamp'] or after['sidecars']!=r['sidecars']:
                raise ValueError('source cache changed during preparation')
            # Hash the staged copy independently, not just bytes read from input.
            actual=hashlib.sha256()
            with (destination/relative).open('rb') as f:
                for block in iter(lambda:f.read(BLOCK),b''):actual.update(block)
            if actual.hexdigest()!=digest:raise ValueError('staged audio digest mismatch')
            staged[id]={'id':id,'file':relative,'bytes':r['bytes'],'sha256':digest,
                        'quality_requested':r['requested'],**r['info']}
        report['queue']=[staged[id] for id in ids]
        with (destination/'session.m3u8').open('x',encoding='utf-8',newline='\n') as f:
            f.write('#EXTM3U\n'+''.join(row['file']+'\n' for row in report['queue']))
            f.flush();os.fsync(f.fileno())
        report['phase']='prepared';write_record(destination,report)
    except Exception as error:
        report['phase']='failed';report['failure_type']=type(error).__name__
        # Partial files and failed records remain for inspection. Never clear an
        # old transaction to force retry; the next attempt needs a new path.
        write_record(destination,report)
        raise
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path);p.add_argument('destination',type=Path)
    p.add_argument('ids',nargs='+');a=p.parse_args()
    result=prepare(a.cache,a.ids,a.destination)
    print(json.dumps({'phase':result['phase'],'tracks':len(result['queue']),'runtime_ready':False}))

if __name__=='__main__':main()
