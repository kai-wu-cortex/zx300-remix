"""One explicit, evidence-bound platform interface transition; no device writes.

The original portable profile is never edited. Only the fixed Qt platform
plugin can change, and only in the separately named eight-row repair layout.
"""
import json
from pathlib import Path
import re
import subprocess
import source_retained

PATH='system/vendor/sony/plugins/platforms/libqeglfs.so'
ABS='/'+PATH
LAYOUT='entry-platform-retained-v1'
SCHEMA=4
TRANSITION='ZXP-TRANSITION2'
BUILD='ZXP-BUILD1'
PROOF_FILES=('build-before.json','build-after.json','link.json','elf.json','loader.json','review.json')
FIELDS={'schema','id','path','profile','parent_sources','source_commit','source_tree','build','before','after','retained'}


def need(ok,message='Invalid fixed platform transition'):
    if not ok:raise ValueError(message)


def metadata(value,nlink=1):
    need(type(value) is dict and set(value)=={'sha256','size','mode','uid','gid','nlink'})
    need(type(value['sha256']) is str and re.fullmatch('[0-9a-f]{64}',value['sha256']))
    need(type(value['size']) is int and 0<value['size']<32*1024**2)
    need(all(type(value[k]) is int for k in ('mode','uid','gid','nlink')) and
         nlink in (1,2) and tuple(value[k] for k in ('mode','uid','gid','nlink'))==(0o755,0,2000,nlink),
         'The plugin must retain root:2000, mode 0755 and the specified fixed link count')
    return value


def paths(entry):return entry[:-2]+(PATH,)+entry[-2:]


def descriptor(u,previous,value):
    need(type(value) is dict and set(value)==FIELDS and value['schema']==TRANSITION and value['path']==PATH)
    for key,size in [('id',16),('profile',64),('parent_sources',64),('source_commit',40),('source_tree',40),('build',64)]:
        u.token(value[key],size)
    need(value['profile']==u.sha(u.canonical(previous['profile'])), 'Original profile changed')
    before,after=metadata(value['before']),metadata(value['after'],2)
    source_retained.node(value["retained"])
    need(before['sha256']==previous['profile']['normal'][ABS], 'Plugin before is not the original interface')
    need(before['sha256']!=after['sha256'], 'An interface repair must contain a new plugin')
    return value


def inherited(u,previous,sources):
    found=[]
    for i,source in enumerate(sources):
        value=source.get('platform_transition')
        if value is None:continue
        descriptor(u,previous,value)
        need(value['id']==source['id'] and value['parent_sources']==u.sha(u.canonical(sources[:i])))
        rows=source['rows'];need(tuple(r['path'] for r in rows)==paths(u.ENTRY_PATHS))
        row=rows[-3];before,after=value['before'],value['after']
        need(row==dict(path=PATH,before=before['sha256'],before_size=before['size'],before_mode=before['mode'],
                       after=after['sha256'],size=after['size'],mode=after['mode']))
        source_retained.linked(u,source,value)
        found.append(value)
    need(len(found)<=1,'Multiple platform transitions require a separate schema review')
    return found


def validate_current(u,previous,meta):
    old=inherited(u,previous,meta.get('sources',[]));value=meta.get('platform_transition')
    if value is None:
        need(meta.get('layout')!=LAYOUT,'Missing platform transition')
        return old
    descriptor(u,previous,value)
    need(not old and meta.get('layout')==LAYOUT and type(meta.get('source_schema')) is int and
         meta['source_schema']==SCHEMA and meta.get('repair_parent') and
         value['id']==meta['id'] and value['source_commit']==meta['commit'] and
         value['parent_sources']==u.sha(u.canonical(meta.get('sources',[]))),
         'Only one explicit first platform repair is supported')
    return [value]


def seed(u,previous,meta):
    entries=validate_current(u,previous,meta)
    return ({PATH:{k:entries[0]['before'][k] for k in ('sha256','size','mode')}} if entries else {})


def normal(u,previous,sources):
    result=dict(previous['profile']['normal'])
    entries=inherited(u,previous,sources)
    if entries:result[ABS]=entries[0]['after']['sha256']
    return result


def stat_guard(u,path,item):
    metadata(item)
    return '\n'.join(['test -f '+path,'test ! -L '+path,
        'test "$($B stat -c %s:%a:%u:%g:%h '+path+')" = '+
        str(item['size'])+':755:0:2000:1',u.hash_guard(path,item['sha256'])])


def current_guard(u,previous,meta,rollback=False):
    validate_current(u,previous,meta);value=meta.get('platform_transition')
    if value is None:return ''
    if meta.get('rows') is None:return source_retained.initial(u,value,meta['id'])
    rows=meta['rows'];need(tuple(r['path'] for r in rows)==paths(u.ENTRY_PATHS))
    _,private,tx=u.paths(meta['id'])
    lines=[source_retained.definitions(meta['id'],rows,meta['pending'],value),
        'if test ! -e '+tx+' && test ! -L '+tx+'; then',
        source_retained.initial(u,value,meta['id']),'else',
        'test -d '+tx,'test ! -L '+tx,u.hash_guard(private+'/pending',meta['pending']),
        'platform_phase=none',
        'if test -e '+tx+'/state || test -L '+tx+'/state; then',
        'test -f '+tx+'/state','test ! -L '+tx+'/state',
        'platform_phase=$($B cat '+tx+'/state)','test "$platform_phase" != none','fi',
        'if test "$platform_phase" != none || test -e '+tx+'/engine-id || test -L '+tx+'/engine-id; then',
        u.hash_guard(tx+'/engine-id',u.sha((source_retained.engine_id(rows)+'\n').encode())),'fi']
    if rollback:
        lines+=['case "$platform_phase" in none|backing-up) ri_before;;',
                'prepared|writing|rolling-back|committed|rolled-back)']
    for i,row in enumerate(rows):
        backup=tx+'/backup/'+str(i)
        lines+=['test -f '+backup,'test ! -L '+backup,u.hash_guard(backup,row['before'])]
    lines+=[stat_guard(u,tx+'/backup/5',value['before'])]
    if rollback:
        lines+=['case "$platform_phase" in', 'committed) ri_after;;',
            'prepared|writing|rolling-back) ri_probe;;','rolled-back) ri_before;;',
            '*) exit 51;; esac;;','*) exit 51;; esac']
    else:lines+=['test "$platform_phase" = committed','ri_after',u.hash_guard('/'+u.CHECKS,rows[-1]['after'])]
    return '\n'.join(lines+['fi'])


def load_build(u,build,commit,tree=None,artifact=None):
    from source_lateboot_r3 import plain,read,canonical_read
    proof=canonical_read(u,build/'platform-build.json')
    need(type(proof) is dict and set(proof)=={'schema','source_commit','source_tree','artifact','evidence'} and
         proof['schema']==BUILD and proof['source_commit']==commit)
    u.token(proof['source_tree'],40)
    if tree is not None:need(proof['source_tree']==tree,'Wrong platform source tree')
    need(type(proof['artifact']) is dict and set(proof['artifact'])=={'name','bytes','sha256'} and
         proof['artifact']['name']=='libqeglfs.so')
    raw=read(build/'libqeglfs.so') if artifact is None else artifact
    need(proof['artifact']==dict(name='libqeglfs.so',bytes=len(raw),sha256=u.sha(raw)))
    import platform_elf
    actual_elf=platform_elf.inspect(raw)
    need(type(proof['evidence']) is dict and set(proof['evidence'])==set(PROOF_FILES))
    evidence={}
    for name in PROOF_FILES:
        content=read(build/name)
        need(proof['evidence'][name]==dict(bytes=len(content),sha256=u.sha(content)), 'Build evidence changed')
        evidence[name]=canonical_read(u,build/name)
    before,after=evidence['build-before.json'],evidence['build-after.json']
    need(before==after and type(before) is dict and set(before)=={'source_commit','source_tree','inputs'} and
         before['source_commit']==commit and before['source_tree']==proof['source_tree'] and
         type(before['inputs']) is dict and len(before['inputs'])>=8,'Incomplete platform input snapshots')
    for name,digest in before['inputs'].items():
        need(type(name) is str and name and '\0' not in name);u.token(digest)
    for name in ('link.json','elf.json','loader.json','review.json'):
        report=evidence[name]
        need(type(report) is dict and report.get('schema')=='ZXP-'+name[:-5].upper()+'1' and
             report.get('source_commit')==commit and report.get('source_tree')==proof['source_tree'] and
             report.get('artifact_sha256')==u.sha(raw) and report.get('success') is True,
             'Missing final link, ABI, dependency or source review evidence')
    need(evidence['link.json'].get('exit_code')==0 and type(evidence['link.json'].get('command')) is list and
         len(evidence['link.json']['command'])>3,'Actual final link command required')
    need(all(evidence['elf.json'].get(k)==v for k,v in actual_elf.items()) and
         type(evidence['loader.json'].get('resolved_needed')) is dict and
         set(evidence['loader.json']['resolved_needed'])==set(actual_elf['needed']) and
         evidence['loader.json'].get('qt_abi')=='5.3' and
         evidence['loader.json'].get('elf_abi')=='ELF32-ARM-EABI5-hardfloat' and
         evidence['loader.json'].get('unresolved')==[], 'Final shared-library and runtime ABI resolution required')
    for name,digest in evidence['loader.json']['resolved_needed'].items():
        platform_elf.soname(name);u.token(digest)
    for key in ('upstream_commit','patch_sha256','toolchain_sha256'):
        u.token(evidence['review.json'][key],40 if key=='upstream_commit' else 64)
    return proof,raw


def read_plugin(u,d,expected):
    code='\n'.join(['test -f '+ABS,'test ! -L '+ABS,u.hash_guard(ABS,expected),
        '$B stat -c %s:%a:%u:%g:%h '+ABS,u.hash_guard(ABS,expected)])
    fields=d.shell(code).split(':')
    need(len(fields)==5 and all(re.fullmatch('[0-9]+',s) for s in fields),'Unknown plugin metadata')
    size,mode,uid,gid,links=fields
    return metadata(dict(sha256=expected,size=int(size),mode=int(mode,8),uid=int(uid),gid=int(gid),nlink=int(links)))


def decorate(u,d,previous,meta,build):
    need(not inherited(u,previous,meta['sources']),'A second plugin transition is not supported')
    tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=u.ROOT,text=True).strip()
    proof,raw=load_build(u,build,meta['commit'],tree)
    record=u.readfile(build/'platform-build.json')
    need(json.loads(u.readfile(build/'build.json')).get('platform_build')==dict(bytes=len(record),sha256=u.sha(record)),
         'The normal candidate manifest must bind the final platform build proof')
    before,retained=source_retained.read_before(u,d,previous['profile']['normal'][ABS])
    after=dict(sha256=u.sha(raw),size=len(raw),mode=0o755,uid=0,gid=2000,nlink=2)
    value=dict(schema=TRANSITION,id=meta['id'],path=PATH,profile=u.sha(u.canonical(previous['profile'])),
        parent_sources=u.sha(u.canonical(meta['sources'])),source_commit=meta['commit'],source_tree=tree,
        build=u.sha(u.readfile(build/'platform-build.json')),before=before,after=after,retained=retained)
    meta.update(layout=LAYOUT,source_schema=SCHEMA,platform_transition=value)
    validate_current(u,previous,meta)
    return before


def archive_build(u,build,work):
    for name in ('platform-build.json',*PROOF_FILES):u.write_new(work/name,u.readfile(build/name))


def validate(u,work,previous,meta):
    validate_current(u,previous,meta)
    value=meta.get('platform_transition')
    if value is None:return
    need(u.sha(u.readfile(work/'platform-build.json'))==value['build'])
    # The immutable installed artifact is kept by index, not copied into a
    # misleading second product path. Read it directly for archive validation.
    artifact=u.readfile(work/'new'/str(len(meta['rows'])-3))
    proof,_=load_build(u,work,meta['commit'],value['source_tree'],artifact)
    need(proof['source_commit']==meta['commit'] and proof['source_tree']==value['source_tree'] and
         proof['artifact']==dict(name='libqeglfs.so',bytes=len(artifact),sha256=u.sha(artifact)) and
         value['after']['sha256']==u.sha(artifact) and value['after']['size']==len(artifact))
    for name in PROOF_FILES:
        raw=u.readfile(work/name);need(proof['evidence'][name]==dict(bytes=len(raw),sha256=u.sha(raw)))
    source_retained.local(u,work,meta,required=(work/'apply-checked').exists() or (work/'apply-verified.json').exists())
    row=meta['rows'][-3];need(row['path']==PATH and row['before']==value['before']['sha256'] and
        row['before_size']==value['before']['size'] and row['before_mode']==0o755 and row['mode']==0o755)


def engine(u,meta,guards,rollback=False):
    if meta.get('platform_transition'):
        import source_platform_engine
        return source_platform_engine.generate(meta['id'],meta['rows'],guards,meta['pending'],
            rollback=rollback,transition=meta['platform_transition'])
    return u.source_engine.generate(meta['id'],meta['rows'],guards,meta['pending'],rollback=rollback)
