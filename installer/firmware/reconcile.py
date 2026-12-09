"""Reconcile one failed-before-engine predecessor without modifying its evidence."""
import hashlib,json,re
from pathlib import Path

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(65536),b''): h.update(block)
    return h.hexdigest()

def validate(p):
    if not isinstance(p,dict) or set(p)!={'id','files','host_journal_sha256'}: raise ValueError('Invalid predecessor binding')
    if not re.fullmatch('[0-9a-f]{16}',p['id']): raise ValueError('Invalid predecessor id')
    required={'engine.sh','rollback.sh','manifest.json','package.bin','admission','host-backup-complete'}
    files=p['files']
    if not isinstance(files,dict) or not required.issubset(files): raise ValueError('Incomplete predecessor inventory')
    backups=set(files)-required
    if not backups or len(backups)>32 or any(not re.fullmatch(r'host-backup/(0|[1-9][0-9]?)',n) for n in backups):
        raise ValueError('Only failed-before-engine predecessor accepted')
    for h in [p['host_journal_sha256'],*files.values()]:
        if not isinstance(h,str) or not re.fullmatch('[0-9a-f]{64}',h): raise ValueError('Invalid predecessor digest')

def device_checks(p):
    validate(p)
    root='/contents/ZX300-FW-'+p['id']
    dirs=['host-backup','new','new/network']
    inventory='\n'.join(sorted(root+'/'+n for n in [*dirs,*p['files']]))
    lines=[f'test -d {root} && test ! -L {root}',
           f'test -z "$($B find {root} -type l)"',
           f'test "$($B find {root} -mindepth 1 | $B sort)" = \'{inventory}\'']
    for d in dirs: lines.append(f'test -d {root}/{d}')
    for n,h in sorted(p['files'].items()):
        lines.append(f'test -f {root}/{n} && test "$($B sha256sum {root}/{n} | $B cut -d " " -f1)" = {h}')
    return '\n'.join(lines)+'\n'

def host_checks(p,parent):
    validate(p)
    root=Path(parent)/('transaction-'+p['id'])
    def check(path,h):
        if path.is_symlink() or (hasattr(path,'is_junction') and path.is_junction()) or not path.is_file() or sha(path)!=h:
            raise RuntimeError('Predecessor evidence changed or unavailable: '+str(path))
    for path in (root,root/'originals'):
        if path.is_symlink() or (hasattr(path,'is_junction') and path.is_junction()) or not path.is_dir():
            raise RuntimeError('Invalid predecessor directory: '+str(path))
    check(root/'journal.json',p['host_journal_sha256'])
    journal=json.loads((root/'journal.json').read_text(encoding='utf-8'))
    if (journal.get('phase')!='activation-requested' or journal.get('intent')!='apply' or
        journal.get('package')!=p['files']['package.bin'] or journal.get('manifest')!=p['files']['manifest.json']):
        raise RuntimeError('Predecessor is not the bound failed apply attempt')
    for n,h in p['files'].items():
        if n.startswith('host-backup/'): check(root/'originals'/n.split('/')[1],h)
