"""Evidence for a four-file drift restoration to an accepted source baseline.

This module never opens a device or executes a command. An observation is not
an authorization to install arbitrary bytes: only four existing application
paths can return to the exact inventory of the verified predecessor. A new
boot, independent result, complete inventory and preserved history are required
before a restoration can become an edge in a later source upgrade.
"""
import json
from pathlib import Path
import re
import uuid

from portable_contract import CHECKS, canonical, hash_guard, need, sha, token
from source_verify import BASE, CATALOG_HELPERS, ENTRY_PATHS

PATHS = ENTRY_PATHS[:4]
MODES = (0o755, 0o755, 0o644, 0o755)
SCHEMA = 'ZXR-PLAN1'
OBS = 'ZXR-OBS1'
LINK = 'ZXR-LINK1'
FIELDS = {'path','before','before_mode','before_size','after','mode','size'}


def paths(ident):
    token(ident,16)
    return ('/tmp/zx-restore-'+ident, '/data/zx300-remix-restore-'+ident,
            '/'+BASE+'restore-'+ident)


def boot(value):
    need(isinstance(value,str) and str(uuid.UUID(value))==value and uuid.UUID(value).int,
         'Expected a canonical nonzero boot UUID')
    return value


def table(data):
    need(isinstance(data,bytes) and data.endswith(b'\n') and b'\r' not in data)
    result = {}
    for line in data.decode('ascii').splitlines():
        # Existing inventories include libstdc++.so.6 and Debian +dfsg names.
        # Permit that literal character, not checksum escapes or path aliases.
        match = re.fullmatch(r'([0-9a-f]{64})  /([-A-Za-z0-9_.@+]+(?:/[-A-Za-z0-9_.@+]+)*)',line)
        need(match and not {'.','..'}.intersection(match[2].split('/')) and match[2] not in result,
             'Malformed or duplicate inventory entry')
        result[match[2]] = match[1]
    need(result and CHECKS not in result, 'Inventory must not contain itself')
    return result


def baseline(previous,sources,checks):
    # The caller must independently load/verify the source archive chain. The
    # inventory fold also rejects discontinuous before/after source rows.
    from portable_upgrade import verify_previous
    from source_upgrade import predecessor_files
    verify_previous(previous)
    need(isinstance(sources,list) and sources, 'A verified source predecessor is required')
    files = predecessor_files(previous,dict(sources=sources))
    latest = sources[-1]
    need(not any(p in files for p in CATALOG_HELPERS), 'Restoration is only for the pre-catalog baseline')
    need(tuple(r['path'] for r in latest['rows'])==ENTRY_PATHS,
         'Expected the accepted music-only baseline')
    expected = {p:r['sha256'] for p,r in files.items() if p!=CHECKS}
    need(table(checks)==expected and sha(checks)==files[CHECKS]['sha256'],
         'Old inventory differs from the accepted predecessor')
    anchor = dict(id=token(latest['id'],16),plan=token(latest['plan']),
                  result=token(latest['result']),history=token(latest['history']),
                  checks=sha(checks),profile=sha(canonical(previous['profile'])))
    return files,anchor


def observation(value,expected,*,after=False):
    keys={'schema','read_only','boot','rows','inventory','helpers_absent'}
    if after:
        keys |= {'system_read_only','launcher_sha256','sony_ui_running','checks_sha256','transaction'}
    need(isinstance(value,dict) and set(value)==keys and value['schema']==OBS and
         value['read_only'] is True, 'Require an explicit read-only observation')
    boot(value['boot'])
    need(value['helpers_absent']==list(CATALOG_HELPERS), 'Both catalog helpers must be absent')
    rows=value['rows']
    need(isinstance(rows,list) and tuple(r.get('path') for r in rows)==PATHS,
         'Observation must contain the fixed four files in order')
    for i,row in enumerate(rows):
        need(set(row)=={'path','sha256','size','mode','uid','links'} and
             type(row['size']) is int and 0<row['size']<12*1024**2 and
             type(row['uid']) is int and row['uid']==0 and
             type(row['links']) is int and row['links']==1 and
             type(row['mode']) is int and row['mode'] in ((0o600,0o644) if i==2 else (0o755,)),
             'Unsafe observed metadata')
        token(row['sha256'])
    actual=value['inventory']
    need(isinstance(actual,dict) and actual.keys()==expected.keys(),
         'Missing or foreign inventory entry')
    for value_hash in actual.values():token(value_hash)
    need(all(actual[r['path']]==r['sha256'] for r in rows), 'Observation disagrees with inventory')
    changed={p for p in expected if expected[p]!=actual[p]}
    need(changed==(set() if after else set(PATHS)), 'Expected exactly the known four drifts')
    if after:
        need(value['system_read_only'] is True and value['sony_ui_running'] is True and
             value['launcher_sha256']==expected[PATHS[3]], 'New boot is not using the restored runtime')
        token(value['checks_sha256'])


def make_plan(ident,challenge,boot_before,previous,sources,observed,checks,history_before):
    files,anchor=baseline(previous,sources,checks)
    token(ident,16);token(challenge);boot(boot_before)
    ids={previous['prior']['id']}|{s['id'] for s in sources}
    ids|={s['interrupted']['id'] for s in sources if 'interrupted' in s}
    need(ident not in ids, 'Restoration must have a distinct identity')
    observation(observed,table(checks))
    need(observed['boot']==boot_before and sha(history_before)==anchor['history'],
         'Observation or original history changed')
    rows=[]
    for i,current in enumerate(observed['rows']):
        old=files[PATHS[i]]
        need(old['mode']==MODES[i], 'Unexpected baseline file mode')
        rows.append(dict(path=PATHS[i],before=current['sha256'],before_mode=current['mode'],
                         before_size=current['size'],after=old['sha256'],size=old['size'],mode=old['mode']))
    return dict(schema=SCHEMA,id=ident,challenge=challenge,boot=boot_before,baseline=anchor,
                observation=sha(canonical(observed)),history_before=sha(history_before),
                system_backup='explicit-skip',rows=rows)


def validate_plan(plan,previous,sources,observed,checks,history_before):
    need(isinstance(plan,dict), 'Invalid restoration plan')
    rebuilt=make_plan(plan['id'],plan['challenge'],plan['boot'],previous,sources,
                      observed,checks,history_before)
    need(plan==rebuilt, 'Restoration plan differs from its independent evidence')


def pending(plan):
    need(plan['schema']==SCHEMA)
    return ('ZXR-P1\n'+token(plan['id'],16)+'\n'+sha(canonical(plan))+'\n').encode('ascii')


def admission_guards(plan,previous,sources,checks,*,rollback=False):
    """Regenerate locked guards; callers first validate the complete plan.

    Rollback allows a mixed four-file state, which the transaction engine must
    validate against originals and staged after bytes. Everything else remains
    pinned to the predecessor. Never run these guards as a standalone updater.
    """
    from source_upgrade import identity
    files,anchor=baseline(previous,sources,checks)
    need(plan['baseline']==anchor and plan['history_before']==anchor['history'])
    ident=token(plan['id'],16)
    lines=[identity(previous,ident,rollback=True,history=anchor['history'],sources=sources).replace(
        'TX=/data/zx300-remix-source-'+ident,'TX=/data/zx300-remix-restore-'+ident),
        hash_guard('/'+CHECKS,anchor['checks'])]
    # Check the original table without admitting its four known drifting paths.
    # Exact table hash above makes this omission a closed allowlist, not a filter
    # supplied by the user. Each omitted target is inspected by the engine.
    expression=' && '.join('$2!="/'+p+'"' for p in PATHS)
    lines += ["$B awk '"+expression+"{print}' /"+CHECKS+' | $B sha256sum -c - >/dev/null']
    for p in CATALOG_HELPERS:
        lines += ['test ! -e /'+p,'test ! -L /'+p]
    if not rollback:
        lines += ['test "$($B cat /proc/sys/kernel/random/boot_id)" = '+boot(plan['boot'])]
        for row in plan['rows']:
            path='/'+row['path']
            lines += ['test -f '+path,'test ! -L '+path,hash_guard(path,row['before']),
                      'test "$($B stat -c %a:%u:%h:%s '+path+')" = '+
                      ('%o:0:1:%d'%(row['before_mode'],row['before_size']))]
    return '\n'.join(lines)


def linked(meta):
    """Every successor carries the same explicit, already verified restore edge."""
    links=meta.get('restores',[])
    need(isinstance(links,list) and len(links)<=1, 'Only one audited restoration edge is supported')
    inherited=[]
    for source in meta.get('sources',[]):
        if source.get('restores'):
            need(not inherited or inherited==source['restores'], 'Restoration ancestry changed')
            inherited=source['restores']
    need(not inherited or links==inherited, 'A successor must preserve its restoration edge')
    ids={s['id'] for s in meta.get('sources',[])}
    ids.update(s['interrupted']['id'] for s in meta.get('sources',[]) if 'interrupted' in s)
    ids.update(meta[k]['id'] for k in ('retained','interrupted') if k in meta)
    if 'id' in meta:ids.add(meta['id'])
    for link in links:
        link_fields(link)
        need(link['id'] not in ids, 'Duplicate restoration identity')
        parents=[s for s in meta.get('sources',[]) if s['id']==link['anchor_id']]
        need(len(parents)==1, 'Restoration anchor is missing')
        parent=parents[0]
        need((link['parent_plan'],link['parent_result'],link['parent_history'])==
             (parent['plan'],parent['result'],parent['history']), 'Restoration anchor changed')
    return links


def _read(work,name):
    p=work/name
    need(p.is_file() and not p.is_symlink() and p.resolve()==p, 'Unsafe restoration archive path')
    return p.read_bytes()


def _json(work,name):
    raw=_read(work,name)
    value=json.loads(raw)
    need(canonical(value)==raw, 'Noncanonical restoration evidence')
    return value


def link_fields(link):
    need(isinstance(link,dict) and set(link)=={'schema','folder','id','anchor_id','parent_plan',
        'parent_result','parent_history','profile','plan','pending','result','engine','history',
        'history_before','rows','boot_before','boot_after','inventory','observation','after_observation',
        'request'}, 'Invalid restoration link fields')
    need(link['schema']==LINK and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._-]*',link['folder']))
    token(link['id'],16);token(link['anchor_id'],16)
    need(link['id']!=link['anchor_id'] and link['boot_before']!=link['boot_after'])
    boot(link['boot_before']);boot(link['boot_after'])
    for key in ('parent_plan','parent_result','parent_history','profile','plan','pending','result','engine',
                'history','history_before','inventory','observation','after_observation','request'):
        token(link[key])
    need(link['history_before']==link['parent_history'])
    rows=link['rows']
    need(isinstance(rows,list) and tuple(r.get('path') for r in rows)==PATHS)
    for i,row in enumerate(rows):
        need(set(row)==FIELDS and type(row['mode']) is int and row['mode']==MODES[i] and
             type(row['before_mode']) is int and row['before_mode'] in ((0o600,0o644) if i==2 else (0o755,)))
        token(row['before']);token(row['after'])
        need(row['before']!=row['after'])
        for key in ('size','before_size'):
            need(type(row[key]) is int and 0<row[key]<12*1024**2)
    need(link['engine']==sha((sha(json.dumps(rows,sort_keys=True).encode())+'\n').encode()),
         'Restore engine identity changed')


def without_history(raw,link):
    """Only peel a verified, exact snapshot in memory. Never delete records."""
    link_fields(link)
    need(sha(raw)==link['history'], 'Restoration history changed')
    _,state,_=paths(link['id'])
    lines=raw.splitlines(keepends=True)
    for item in (state,'directory',link['pending']+'  '+state+'/pending',link['result']+'  '+state+'/result'):
        entry=(item+'\n').encode('ascii')
        need(lines.count(entry)>=1 if item=='directory' else lines.count(entry)==1,
             'Missing or repeated restoration evidence')
        lines.remove(entry)
    before=b''.join(lines)
    need(sha(before)==link['history_before'], 'Unrelated history changed during restoration')
    return before


def verify_archive(work,previous,sources):
    """Load a completed local restoration. Missing result is always fatal.

    ``sources`` must be the verified prefix ending at this edge's anchor. No
    side effects and no admission based on a host-created plan alone.
    """
    from source_reconcile_engine import generate
    work=Path(work)
    need(work.is_absolute() and work.is_dir() and not work.is_symlink() and work.resolve()==work)
    allowed={'plan.json','observation.json','checks.before','history-before','apply.sh','apply-requested',
             'apply-reboot','pending','result','after-observation.json','history-after','restore-verified.json',
             'originals','new'}
    need({p.name for p in work.iterdir()}==allowed, 'Incomplete or unexpected restoration archive')
    plan=_json(work,'plan.json');observed=_json(work,'observation.json')
    checks=_read(work,'checks.before');before=_read(work,'history-before')
    validate_plan(plan,previous,sources,observed,checks,before)
    need(_read(work,'pending')==pending(plan))
    code=generate(plan['id'],plan['rows'],admission_guards(plan,previous,sources,checks),
                  sha(pending(plan)),plan['baseline']['checks'])
    need(_read(work,'apply.sh')==code, 'Restoration engine differs from validated generator')
    request=canonical(dict(boot=plan['boot'],engine=sha(code)))
    need(_read(work,'apply-requested')==request==_read(work,'apply-reboot'),
         'Restoration request or reboot was not confirmed')
    for name,key,size in (('originals','before','before_size'),('new','after','size')):
        folder=work/name
        need(folder.is_dir() and not folder.is_symlink() and folder.resolve()==folder and
             {p.name for p in folder.iterdir()}=={'0','1','2','3'})
        for i,row in enumerate(plan['rows']):
            raw=_read(folder,str(i))
            need(sha(raw)==row[key] and len(raw)==row[size], 'Restoration material changed')
    after=_json(work,'after-observation.json')
    observation(after,table(checks),after=True)
    need(after['boot']!=plan['boot'], 'Independent restoration boot is missing')
    engine_identity=sha(json.dumps(plan['rows'],sort_keys=True).encode())
    need(after['checks_sha256']==sha(checks) and after['transaction']==dict(
        state='committed',engine_id=engine_identity,pending=sha(pending(plan)),
        backups=[r['before'] for r in plan['rows']]), 'Restoration transaction is not independently committed')
    for r,row in zip(after['rows'],plan['rows']):
        need((r['sha256'],r['mode'],r['size'])==(row['after'],row['mode'],row['size']))
    plan_hash=sha(canonical(plan))
    result=('ZXR-R1\n'+plan['id']+'\n'+plan_hash+'\n'+plan['challenge']+'\n'+
            plan['baseline']['checks']+'\n'+after['boot']+'\n').encode('ascii')
    need(_read(work,'result')==result, 'Missing or inconsistent independent restoration result')
    history=_read(work,'history-after')
    link=dict(schema=LINK,folder=work.name,id=plan['id'],anchor_id=plan['baseline']['id'],
              parent_plan=plan['baseline']['plan'],parent_result=plan['baseline']['result'],
              parent_history=plan['baseline']['history'],profile=plan['baseline']['profile'],
              plan=plan_hash,pending=sha(pending(plan)),result=sha(result),
              engine=sha((engine_identity+'\n').encode()),
              history=sha(history),history_before=sha(before),rows=plan['rows'],boot_before=plan['boot'],
              boot_after=after['boot'],inventory=sha(checks),observation=sha(canonical(observed)),
              after_observation=sha(canonical(after)),request=sha(request))
    need(without_history(history,link)==before)
    proof=dict(schema='ZXR-VERIFIED1',phase='verified',id=plan['id'],installed=plan_hash,
               history=sha(history),result=sha(result),observation=sha(canonical(after)),
               request=sha(request),system_backup='explicit-skip')
    need(_json(work,'restore-verified.json')==proof, 'Restoration final verification is incomplete')
    return link


def checks(links):
    """Persistent proofs used by host probes and the future boot verifier."""
    if links:
        for link in links:link_fields(link)
        expected=sorted(p for link in links for p in paths(link['id'])[1:])
        need(len(expected)==len(set(expected)), 'Repeated restoration directories')
        yield ('restore_dirs=$(for x in /system/vendor/rockbox-zx300/restore-* /data/zx300-remix-restore-*; do\n'
               ' if test -e "$x" || test -L "$x"; then test -d "$x" && test ! -L "$x" || exit 63; '
               '$B printf "%s\\n" "$x"; fi\n'
               'done) || exit 63\nrestore_dirs=$($B printf "%s\\n" "$restore_dirs" | $B sort)\n'
               'test "$restore_dirs" = "'+'\n'.join(expected)+'"')
    for link in links:
        link_fields(link)
        _,state,tx=paths(link['id'])
        lines=['test -d '+p+'\ntest ! -L '+p for p in (state,tx,tx+'/backup')]
        lines+=['test ! -e '+state+'/enabled.saved','test ! -L '+state+'/enabled.saved']
        proofs=[(state+'/pending',link['pending']),(state+'/result',link['result']),
                (tx+'/state',sha(b'committed\n')),(tx+'/engine-id',link['engine'])]
        for path,digest in proofs:
            lines+=['test -f '+path,'test ! -L '+path,hash_guard(path,digest)]
        yield '\n'.join(lines)
        for i,row in enumerate(link['rows']):
            path=tx+'/backup/'+str(i)
            yield '\n'.join(['test -f '+path,'test ! -L '+path,hash_guard(path,row['before']),
                 'test "$($B stat -c %a:%u:%h:%s '+path+')" = '+
                 ('%o:0:1:%d'%(row['before_mode'],row['before_size']))])
