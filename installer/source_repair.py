"""Explicit source schema 2 repair parent. No fabricated verified receipts.

Integration is a separate reviewed source_upgrade overlay. Current support is
one late-boot edge and the existing seven-path entry layout, only the separately declared fixed platform transition.
"""
import json
from pathlib import Path
import re
import secrets
import source_lateboot_r3 as observation

SCHEMA=2
EDGE='ZXL-SOURCE-EDGE1'


def fields(u,archive,source,previous):
    # This first explicit consumer supports one observed legacy edge. Check
    # before calling load_plan through the collector: a fabricated cyclic
    # schema-2 anchor must not reset the existing recursive depth counter.
    parent_meta=observation.canonical_read(u,source/'plan.json')
    observation.need(not any(key in parent_meta for key in
        ('source_schema','repair_parent','repair_preflight','lateboot_edges')),
        'A second late-boot repair edge needs a separate bounded schema review')
    result=observation.verify_archive(u,archive,source,previous)
    request=observation.canonical_read(u,archive/'request.json')
    anchor=observation.anchor(u,source,previous,observation.read(archive/'original-device-receipt.bin'),
                              observation.read(archive/'prior-history.bin'))
    members={name:u.sha(observation.read(archive/name)) for name in sorted(observation.FINAL_FILES)}
    edge=dict(schema=EDGE,folder=archive.name,source_folder=source.name,source_id=anchor.meta['id'],
        observation=u.sha(observation.read(archive/'observation.json')),members=members,
        receipt_boot=anchor.first_boot,observed_boot=result['observed_boot'],
        plan=u.sha(anchor.plan),incident=request['incident'],history=result['history'],
        stability='failed-observed',admission='lateboot-repair-only')
    rows=anchor.meta['rows']
    engine=u.sha((u.sha(json.dumps(rows,sort_keys=True).encode())+'\n').encode())
    link=dict(folder=source.name,id=anchor.meta['id'],plan=u.sha(anchor.plan),history=result['history'],
        rows=rows,pending=anchor.meta['pending'],result=u.sha(anchor.receipt),engine=engine,
        admission='lateboot-repair-only',lateboot_edge=u.sha(u.canonical(edge)))
    if anchor.meta.get('restores'):link['restores']=u.source_reconcile.linked(anchor.meta)
    # The collector currently rejects a pending-only child on this anchor;
    # earlier known interruptions remain in its unchanged ancestor links.
    return anchor,edge,link,result


def edge_archive(work,edge):
    observation.need(type(edge) is dict and edge.get('schema')==EDGE,'Unknown late-boot edge schema')
    for key in ('folder','source_folder'):
        observation.need(type(edge.get(key)) is str and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._-]*',edge[key]),
                         'Expected a sibling late-boot archive')
    archive=observation.plain(work.parent/edge['folder'],True)
    source=observation.plain(work.parent/edge['source_folder'],True)
    observation.need(work not in (archive,source) and archive!=source,'Distinct repair archives required')
    return archive,source


def resolved(u,work,previous,edge):
    archive,source=edge_archive(work,edge)
    anchor,expected,link,result=fields(u,archive,source,previous)
    observation.need(u.canonical(edge)==u.canonical(expected),'Late-boot edge changed')
    return archive,anchor,link,result


def direct_parent(u,work,previous,meta,depth):
    observation.need(depth<16,'Source chain depth exceeds existing bound')
    edges=meta.get('lateboot_edges')
    observation.need(type(edges) is list and len(edges)==1,'Exactly one explicit late-boot edge is supported')
    _,anchor,link,_=resolved(u,work,previous,edges[0])
    observation.need(meta.get('repair_parent')==anchor.meta['id'],'Repair parent mismatch')
    sources=anchor.meta.get('sources',[])+[link]
    observation.need(len(sources)<=16,'Source chain capacity review required; do not truncate history')
    return sources,anchor.meta.get('retained')


def validate(u,work,previous,meta):
    edges=meta.get('lateboot_edges')
    if not edges:
        observation.need('source_schema' not in meta and 'repair_parent' not in meta and
                         'repair_preflight' not in meta and 'lateboot_edges' not in meta,
                         'Missing explicit repair edge')
        return
    observation.need(meta.get('source_schema')==(u.source_platform.SCHEMA if meta.get('platform_transition') else SCHEMA) and type(meta['source_schema']) is int and
                     type(edges) is list and len(edges)==1,'Unsupported source repair schema')
    archive,anchor,link,result=resolved(u,work,previous,edges[0])
    sources=meta.get('sources',[])
    matches=[(i,s) for i,s in enumerate(sources) if s.get('admission')=='lateboot-repair-only']
    observation.need(len(matches)==1 and matches[0][1]==link and
                     sources[:matches[0][0]]==anchor.meta.get('sources',[]),
                     'Repair edge does not match the complete authenticated source prefix')
    observation.need(all('admission' not in s or s is matches[0][1] for s in sources),
                     'Unknown source admission kind')
    if 'repair_parent' in meta:
        observation.need(meta['layout']==(u.source_platform.LAYOUT if meta.get('platform_transition') else 'entry-v1') and sources[-1]==link and
                         meta['repair_parent']==anchor.meta['id'] and
                         meta['boot']==result['observed_boot'] and
                         meta['commit']!=anchor.meta['commit'] and
                         not meta.get('interrupted'),'Invalid initial repair plan')
        raw=observation.read(work/'repair-preflight.bin')
        observation.need(u.sha(raw)==meta.get('repair_preflight'),'Repair preflight changed')
        req=observation.canonical_read(u,archive/'request.json')
        snapshots=observation.parse_capture(u,anchor,raw,req['observation_id'])
        observation.need(snapshots[0]['boot']==meta['boot'],'Repair preflight boot changed')
    else:
        observation.need('repair_preflight' not in meta and matches[0][0]<len(sources)-1,
                         'Ordinary continuation requires its own verified repair predecessor')


def _first_records(raw):
    """Called only after the complete capture parser verified both snapshots."""
    first=raw.split(b'ZXL-END ',1)[0].decode('ascii')
    return [line.split('|') for line in first.splitlines() if line.startswith(('FILE|','BACKUP|','TRANSACTION|'))]


def _observed_hash_guard(u,path,digest):
    """Only for authenticated late-boot evidence; allow literal package '+'."""
    observation.safe_path(path)
    observation.need('..' not in path,'Unsafe observed hash path')
    return 'test "$($B sha256sum '+path+' | $B cut -d " " -f1)" = '+u.token(digest)


def live_guards(u,work,previous,meta):
    """Extra read-only checks inserted inside the existing engine's locks."""
    validate(u,work,previous,meta)
    observation.need('repair_parent' in meta,'Only the initial repair needs its exact observed boot')
    raw=observation.read(work/'repair-preflight.bin')
    lines=['test "$($B cat /proc/sys/kernel/random/boot_id)" = '+meta['boot'],observation.CONTENTS_GUARD,
           u.source_engine.PAN_IDLE,u.source_engine.CATALOG_IDLE,
           'test "$($B wc -l < /proc/swaps)" = 1']
    # Preserve the observed group where the package has no gid metadata; no
    # changed path or permission is accepted merely because its hash matches.
    for _,path,digest,stat in _first_records(raw):
        observation.safe_path(path);u.token(digest)
        observation.need(re.fullmatch(r'[0-9]+:[0-7]+:0:[0-9]+:1',stat),'Invalid bound repair metadata')
        lines += ['test -f '+path,'test ! -L '+path,
            'test "$($B stat -c %s:%a:%u:%g:%h '+path+')" = '+stat,_observed_hash_guard(u,path,digest),
            'test "$($B stat -c %s:%a:%u:%g:%h '+path+')" = '+stat]
    return '\n'.join(lines)


def prepare(u,d,work,build,commit,archive,*,platform=False):
    """Read-only device preparation; writes only a new local source archive."""
    work=Path(work).absolute();build=observation.plain(build,True);archive=observation.plain(archive,True)
    observation.plain(work.parent,True)
    observation.need(not work.exists() and not work.is_symlink() and work.resolve()==work and
                     work.parent==archive.parent and u.ROOT not in work.parents,
                     'Keep a new repair archive beside all original evidence, outside the checkout')
    observation.need(u.token(commit,40)==u.source_head(),'Use the actual clean fetched source commit')
    previous=u.original(d)
    req=observation.canonical_read(u,archive/'request.json')
    observation.need(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._-]*',req['source_folder']), 'Invalid anchor folder')
    source=observation.plain(work.parent/req['source_folder'],True)
    anchor,edge,link,result=fields(u,archive,source,previous)
    observation.need(commit!=anchor.meta['commit'],'Repair requires a new source commit')
    sources=anchor.meta.get('sources',[])+[link]
    observation.need(len(sources)<=16,'Source capacity exceeded; preserve all ancestors')
    meta=dict(id=secrets.token_hex(8),commit=commit,challenge=secrets.token_hex(32),
        parent=u.sha(u.canonical(previous)),system_backup='explicit-skip',layout='entry-v1',
        source_schema=SCHEMA,lateboot_edges=[edge],repair_parent=anchor.meta['id'],sources=sources)
    if anchor.meta.get('retained'):meta['retained']=anchor.meta['retained']
    if anchor.meta.get('restores'):meta['restores']=u.source_reconcile.linked(anchor.meta)
    plugin_before=u.source_platform.decorate(u,d,previous,meta,build) if platform else None
    script=u.source_entry(commit)
    targets=u.plan_paths(meta)
    inputs=[script if path==u.ENTRY else u.readfile(build/Path(path).name) for path in targets[:-2]]
    proof=json.loads(u.readfile(build/'build.json'))
    proof[Path(u.ENTRY).name]=dict(bytes=len(script),sha256=u.sha(script))
    observation.need(proof['source_commit']==commit,'Wrong repair build source')
    for path,data in zip(targets,inputs):
        observation.need(proof[Path(path).name]==dict(bytes=len(data),sha256=u.sha(data)),'Wrong repair artifact')
    u.source_folders(d,meta)
    facts=u.admit_before(d,previous,meta)
    observation.need(facts['boot']==result['observed_boot'],'Observe the new boot before attempting repair')
    # Real second locked capture, not a dictionary of booleans from the host.
    capture=d.raw(observation.script(u,anchor,req['observation_id']).decode('ascii'),1200)
    snapshots=observation.parse_capture(u,anchor,capture,req['observation_id'])
    observation.need(snapshots[0]['boot']==facts['boot'],'Boot changed during repair admission')
    if platform:
        observed,observed_node=u.source_retained.read_before(u,d,plugin_before['sha256'])
        observation.need(observed==plugin_before and observed_node==meta['platform_transition']['retained'],'Plugin changed during preparation')
    meta.update(boot=facts['boot'],transactions=facts['transactions'],repair_preflight=u.sha(capture))
    artifacts,pending,rows=u.payload(previous,meta,inputs)
    meta.update(rows=rows,pending=u.sha(pending))
    space=[int(n) for n in d.shell('for x in /tmp /data /system; do $B df -k "$x" | $B awk \'END{print $4}\'; done').split()]
    size=sum(r['size']+r['before_size'] for r in rows)
    observation.need(len(space)==3 and space[0]*1024>size+4*1024**2 and space[1]>=1024 and
                     space[2]*1024>3*size+16*1024**2,'Not enough repair staging and backup space')
    # Nothing is staged on the device by this entry. A failure retains this
    # new local partial archive and never changes any predecessor record.
    work.mkdir();(work/'new').mkdir();(work/'originals').mkdir()
    for index,row in enumerate(rows):
        observation.need(row['before'] is not None,'Repair cannot add files')
        dest=work/'originals'/str(index)
        d.pull('/'+row['path'],dest)
        observation.need(u.sha(u.readfile(dest))==row['before'] and dest.stat().st_size==row['before_size'],
                         'Repair original differs from observed parent')
        u.write_new(work/'new'/str(index),artifacts[row['path']])
    if platform:u.source_platform.archive_build(u,build,work)
    u.write_new(work/'repair-preflight.bin',capture)
    u.write_new(work/'build.json',u.canonical(proof))
    u.write_new(work/'pending',pending)
    u.write_new(work/'plan.json',u.canonical(meta))
    validate(u,work,previous,meta)
    u.check_artifacts(work,previous,meta)
    u.source_platform.validate(u,work,previous,meta)
    print('SOURCE_REPAIR_PREPARED',meta['id'],'RX',meta['transactions'],'verified originals',len(rows),flush=True)
    return meta
