#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
import re,sys,hashlib,shutil
from pathlib import Path
EXPORTS='shift_lo shift_hi shift_gain spawn_lo spawn_hi next_seed cell is_over max_exp'.split()
MARK='ZX300_MERGE2048_V1_BEGIN'

def convert(raw):
    # Binaryen's wasm2js standalone output exposes named ES-module exports.
    # Wrap it in a function for Qt 5's ordinary JavaScript engine.
    found=set(re.findall(r'\bexport\s+(?:var|let|const|function)\s+([\w$]+)',raw))
    if not set(EXPORTS)<=found:
        raise SystemExit('Unexpected wasm2js exports: '+str(found))
    if re.search(r'^\s*import\b',raw,re.M):
        raise SystemExit('Engine is not self-contained')
    out=re.sub(r'\bexport\s+(?=(?:var|let|const|function)\b)','',raw)
    out=re.sub(r'\b(?:let|const)\s+(?=[\w$])','var ',out)
    if re.search(r'\bexport\s+\{|\bimport\s+|=>',out):
        raise SystemExit('Unsupported generated JavaScript syntax')
    # Old QV4 versions may not provide the ES6 integer arithmetic helpers.
    prefix='''var Math=(function(m){
var p={};
p.imul=m.imul||function(a,b){var ah=(a>>>16)&65535,al=a&65535,bh=(b>>>16)&65535,bl=b&65535;return (al*bl+(((ah*bl+al*bh)&65535)<<16))|0;};
p.clz32=m.clz32||function(a){a=a>>>0;var n=32;while(a){a=a>>>1;n--;}return n;};
p.fround=m.fround||function(a){return a;};
p.abs=m.abs;p.min=m.min;p.max=m.max;p.sqrt=m.sqrt;p.floor=m.floor;p.ceil=m.ceil;p.trunc=m.trunc||function(x){return x<0?m.ceil(x):m.floor(x);};
return p;
})(entryMath);
'''
    # Math is a local variable only inside generated code. Do not rely on
    # function-scope shadowing of QML's outer Math object.
    return 'var entryMathGlobal=entryMath;\nreturn (function(entryMath){\n'+prefix+out+'\nreturn {'+','.join(f'{x}:{x}' for x in EXPORTS)+'};\n})(entryMathGlobal);'
def build(raw_path,output):
    js=convert(Path(raw_path).read_text(encoding='utf-8'))
    Path(output).write_text('function mergeEngineFactory(entryMath){\n'+js+'\n}\n',encoding='utf-8')
    print('MERGE_RUST_JS_OK')

def fix_unused_memory(engine):
    names={'HEAP8':'Int8Array','HEAP16':'Int16Array','HEAP32':'Int32Array',
    'HEAPU8':'Uint8Array','HEAPU16':'Uint16Array','HEAPU32':'Uint32Array',
    'HEAPF32':'Float32Array','HEAPF64':'Float64Array'}
    lines=[x.strip() for x in engine.splitlines() if re.search(r'\b(?:HEAP\w*|newHEAP\w*)\b',x)]
    expected=[f'var {k} = new {v}(buffer);' for k,v in names.items()]
    expected += ['var newHEAP8 = new Int8Array(newBuffer);','newHEAP8.set(HEAP8);']
    expected += [f'{k} = new {v}(newBuffer);' for k,v in names.items()]
    # Not only the number of occurrences, but the complete line must match.
    if sorted(lines)!=sorted(expected):raise ValueError('Unexpected heap access; refusing to emulate memory')
    allocs=[x.strip() for x in engine.splitlines() if re.search(r'\bArrayBuffer\b',x)]
    if not (len(allocs)==2 and allocs[0]=='var buffer = new ArrayBuffer(65536);' and re.fullmatch(r'var newBuffer = new ArrayBuffer\(Math_imul\(newPages, 65536\)\);',allocs[1])):raise ValueError('Unknown memory allocation pattern')
    a='var buffer = new ArrayBuffer(65536);'
    # The Rust module proven here has no runtime linear-memory operations.
    # Small descriptors preserve the unused memory metadata without allocating
    # typed arrays or polyfilling general WebAssembly memory.
    stub='''// ZX300_ARRAYBUFFER_FIX_V1
     function zxMergeEmptyBuffer(n){this.byteLength=n;}
     function zxMergeEmptyView(b){this.buffer=b;this.byteLength=b.byteLength;this.set=function(v){};}
     '''
    fixed=engine.replace(a,stub+a,1)
    fixed=re.sub(r'\bnew ArrayBuffer\(', 'new zxMergeEmptyBuffer(',fixed)
    fixed=re.sub(r'\bnew (?:Int8Array|Int16Array|Int32Array|Uint8Array|Uint16Array|Uint32Array|Float32Array|Float64Array)\(', 'new zxMergeEmptyView(',fixed)
    if re.search(r'\bnew (?:ArrayBuffer|(?:Int|Uint|Float)\d+Array)\(',fixed):raise ValueError('Unsupported typed array allocation')
    return fixed


def assemble(raw_path, output):
    root=Path(__file__).resolve().parent
    output=Path(output)
    output.mkdir(parents=True, exist_ok=True)
    factory='function mergeEngineFactory(entryMath){\n'+convert(Path(raw_path).read_text(encoding='utf-8'))+'\n}\n'
    factory=fix_unused_memory(factory)
    (output/'engine.js').write_text(factory,encoding='utf-8')
    source=root/'games'
    games=output/'games';games.mkdir(exist_ok=True)
    for file in source.glob('*.qml'):
        shutil.copyfile(file,games/file.name)
    template=(source/'Merge2048.qml.in').read_text(encoding='utf-8')
    if template.count('/*__RUST_ASMJS__*/')!=1:raise SystemExit('Bad Rust engine slot')
    merge=template.replace('/*__RUST_ASMJS__*/',factory)
    if 'Integration fixture only' in merge or 'next_seed:function(s){return s+1;}' in merge:raise SystemExit('Test engine is not distributable')
    out=games/'Merge2048.qml';out.write_text(merge,encoding='utf-8')
    digest=hashlib.sha256(out.read_bytes()).hexdigest()
    alias='.runtime-'+digest[:16]+'/Merge2048.qml'
    aliasfile=games/alias;aliasfile.parent.mkdir(exist_ok=True);shutil.copyfile(out,aliasfile)
    hub=(source/'Hub.qml.in').read_text(encoding='utf-8')
    if hub.count('__MERGE_RUNTIME_PATH__')!=1:raise SystemExit('Bad fallback slot')
    (games/'Hub.qml').write_text(hub.replace('__MERGE_RUNTIME_PATH__',alias),encoding='utf-8')
    manifest=''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.relative_to(games).as_posix()+'\n' for f in sorted(games.rglob('*.qml')))
    (output/'SHA256SUMS').write_text(manifest,encoding='utf-8')
    print('MERGE_RUST_JS_OK')

if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Usage: python3 build.py engine.raw.js output-dir')
    assemble(sys.argv[1],sys.argv[2])
