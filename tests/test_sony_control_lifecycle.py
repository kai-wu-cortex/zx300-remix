#!/usr/bin/env python3
"""Build and run actual Sony worker/parent/controller and release observers.

No device, network, audio, source modifications, or downloaded dependencies.
Pass existing Zig, rustc and cJSON locations explicitly. --arm-link additionally
compiles/links the real launcher and reader, but never executes the ARM files.
Example:
 python tests/test_sony_control_lifecycle.py --build /tmp/sony-check \
   --zig /tools/zig --rustc /tools/rustc --cjson /tools/cJSON --arm-link
"""
from pathlib import Path
import argparse,hashlib,json,os,re,shutil,struct,subprocess

def function(text,name):
    m=re.search(r'(?m)^(?:static(?: inline)? )?(?:bool|int|uint32_t|void) '+name+r'\(',text)
    if not m:raise ValueError('Missing actual function: '+name)
    opening=text.index('{',m.start());i=opening+1;depth=1
    while depth:
        depth+=(text[i]=='{')-(text[i]=='}');i+=1
    return text[m.start():i]

def structure(text,name):
    p=text.index('struct '+name+' {');return text[p:text.index('\n};',p)+3]

def elf_check(path):
    data=path.read_bytes()
    assert data[:7]==b'\x7fELF\x01\x01\x01'
    machine=struct.unpack_from('<H',data,18)[0]
    flags=struct.unpack_from('<I',data,36)[0]
    phoff=struct.unpack_from('<I',data,28)[0]
    size,count=struct.unpack_from('<HH',data,42)
    interp=[]
    for i in range(count):
        kind,offset,_,_,filesz=struct.unpack_from('<IIIII',data,phoff+i*size)
        if kind==3:interp.append(data[offset:offset+filesz].rstrip(b'\0').decode())
    assert machine==40 and flags&0x400 and interp==['/lib/ld-linux-armhf.so.3']
    return {'path':str(path),'sha256':hashlib.sha256(data).hexdigest(),'machine':machine,'hard_float':True,'pt_interp':interp}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',type=Path,default=Path(__file__).resolve().parents[1])
    ap.add_argument('--build',type=Path,required=True)
    ap.add_argument('--zig',type=Path,required=True);ap.add_argument('--rustc',type=Path,required=True)
    ap.add_argument('--cjson',type=Path,required=True);ap.add_argument('--arm-link',action='store_true')
    args=ap.parse_args();source=args.source.resolve();work=args.build.resolve()
    assert not work.exists(),'Use a fresh build directory'
    assert source not in work.parents,'Build outputs must be outside the source tree'
    work.mkdir(parents=True);logs=work/'logs';logs.mkdir()
    native=source/'tools/native-cloud';tests=source/'tests'
    zig=args.zig.resolve();rust=args.rustc.resolve();cjson=args.cjson.resolve()
    env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(work/'zig-global'),ZIG_LOCAL_CACHE_DIR=str(work/'zig-local'))
    commands=[];inputs={}
    for base in [source/'tools',tests]:
        for p in base.rglob('*'):
            if p.is_file() and p.suffix in {'.h','.c','.cpp','.hpp','.rs','.inc','.py','.in'}:
                inputs[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    for p in [zig,rust,cjson/'cJSON.c',cjson/'cJSON.h']:
        inputs[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    def run(name,cmd):
        print(name,flush=True)
        result=subprocess.run(list(map(str,cmd)),cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        (logs/(name+'.txt')).write_text(result.stdout,encoding='utf8')
        commands.append({'name':name,'command':list(map(str,cmd)),'exit_code':result.returncode})
        (logs/'commands.json').write_text(json.dumps(commands,indent=2),encoding='utf8')
        if result.returncode:raise RuntimeError(name+' failed: '+result.stdout)
    parent=(native/'sony_stream_parent.c').read_text(encoding="utf-8")
    controller=(native/'sony_catalog_controller.h').read_text(encoding="utf-8")
    channel=(native/'sony_catalog_channel.h').read_text(encoding="utf-8");handoff=(native/'sony_catalog_handoff.h').read_text(encoding="utf-8")
    names=['sp_request_tid','sp_frame','sp_close','sp_cancel','sp_take','sp_bind','sp_stop','sp_step']
    body=(tests/'sony_control_lifecycle_test.c.in').read_text(encoding="utf-8")
    body=body.replace('@PARENT@','\n'.join(function(parent,n) for n in names))
    body=body.replace('@STRUCTURES@','\n'.join([structure(channel,'sc_request'),structure(channel,'sc_report'),structure(handoff,'sc_observation'),structure(handoff,'sc_slot'),structure(controller,'sc_control')]))
    body=body.replace('@CHANNEL@',function(channel,'sc_request_ok')+'\n'+function(channel,'sc_report_ok'))
    body=body.replace('@CONTROLLER@','\n'.join(function(controller,n) for n in ['sc_read','sc_close_index','sc_receive','sc_drain','sc_poll']))
    (work/'test_control.c').write_text(body,encoding='utf8')
    run('rust-tests-compile',[rust,'--edition=2021','--test',native/'rust-lite/policy.rs','-o',work/'rust-tests.exe'])
    run('rust-worker-tests',[work/'rust-tests.exe','sony_worker::','--nocapture'])
    run('host-policy-compile',[rust,'--edition=2021','--target','x86_64-pc-windows-gnu','--crate-type','staticlib','-C','opt-level=1','-C','panic=abort',native/'rust-lite/policy.rs','-o',work/'libpolicy.a'])
    common=[zig,'cc','-std=c11','-Wall','-Wextra','-Werror','-O1','-UNDEBUG','-I'+str(native),'-I'+str(source/'tools'),'-I'+str(cjson)]
    run('control-compile',[*common,work/'test_control.c',cjson/'cJSON.c',work/'libpolicy.a',native/'rust-lite/eh_abort.c','-o',work/'control-tests.exe'])
    run('control-tests',[work/'control-tests.exe'])
    release_fixture=tests/'sony_release_observer_test.c.in'
    if release_fixture.exists():
        text=release_fixture.read_text(encoding="utf-8")
        text=text.replace('@AUDIO_PREDICATE@',function((source/'tools/zx300_launcher.c').read_text(encoding="utf-8"),'audio_idle_checked'))
        transport=(native/'decoder_transport.h').read_text(encoding="utf-8")
        text=text.replace('@DECODER_PREDICATES@','\n'.join(function(transport,n) for n in ['decoder_power_pending','decoder_power_detached']))
        text=text.replace('@EXIT_PREDICATE@',function((native/'sony_release.h').read_text(encoding="utf-8"),'sony_exit_wait'))
        (work/'test_release.c').write_text(text,encoding='utf8')
        run('release-compile',[*common,work/'test_release.c',cjson/'cJSON.c','-o',work/'release-tests.exe'])
        run('release-tests',[work/'release-tests.exe'])
    elf=[]
    if args.arm_link:
        target=['-target','arm-linux-gnueabihf.2.23','-mcpu=cortex_a7','-mfpu=vfpv3-d16','-mfloat-abi=hard','-std=c11','-O1','-Wall','-Wextra','-Werror','-DZX_SONY_CATALOG_LAB']
        run('arm-parent-compile',[zig,'cc',*target,'-c',native/'sony_stream_parent.c','-o',work/'parent.o'])
        run('arm-reader-compile',[zig,'cc',*target,'-c',native/'sony_stream_reader.c','-o',work/'reader.o'])
        run('arm-policy-compile',[rust,'--edition=2021','--target','armv7-unknown-linux-gnueabihf','--crate-type','staticlib','-C','opt-level=s','-C','panic=abort','-C','codegen-units=1','-C','target-cpu=cortex-a7','-C','relocation-model=pic',native/'rust-lite/policy.rs','-o',work/'libpolicy-arm.a'])
        flags=[*target,'-O2','-Wno-misleading-indentation','-ffunction-sections','-fdata-sections','-DZX300_RUST_LITE','-DZX300_VAR_SWAP=1','-I'+str(cjson),'-I'+str(native/'qr')]
        objects=[]
        for name,p in [('launcher',source/'tools/zx300_launcher.c'),('eh_abort',native/'rust-lite/eh_abort.c'),('cjson',cjson/'cJSON.c'),('qrcodegen',native/'qr/qrcodegen.c')]:
            run('arm-'+name+'-compile',[zig,'cc',*flags,'-MD','-MF',work/(name+'.d'),'-c',p,'-o',work/(name+'.o')]);objects.append(work/(name+'.o'))
        run('arm-launcher-link',[zig,'cc',*target[:8],*objects,work/'parent.o',work/'libpolicy-arm.a','-Wl,--gc-sections','-ldl','-lpthread','-lm','-lrt','-o',work/'launcher'])
        run('arm-reader-link',[zig,'cc',*target[:8],work/'reader.o',work/'eh_abort.o',work/'libpolicy-arm.a','-Wl,--gc-sections','-ldl','-lpthread','-lm','-lrt','-o',work/'sony-stream-catalog-reader'])
        elf=[elf_check(work/n) for n in ['launcher','sony-stream-catalog-reader']]
        (logs/'elf-static.json').write_text(json.dumps(elf,indent=2),encoding='utf8')
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==sha for p,sha in inputs.items()),'Input changed during test'
    (logs/'summary.json').write_text(json.dumps({'commands':commands,'inputs':inputs,'input_contents_unchanged':True,'arm_files':elf,'device_accessed':False,'limitations':['OS calls in host C tests are injected; real production worker/controller/predicates are compiled','ARM output is only compiled/linked, not executed']},indent=2),encoding='utf8')
    print('All requested host/compile checks passed.')

if __name__=='__main__':main()
