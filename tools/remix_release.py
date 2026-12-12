"""Bind one exact public release transition into the recovery manifest."""
import hashlib
import re
from pathlib import Path

def version(text):
    if not isinstance(text,str) or not re.fullmatch(r'(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}',text):
        raise ValueError('Expected a numeric Remix version (major.minor.patch)')
    return tuple(map(int,text.split('.')))

def transition(profile):
    release=profile.get('release')
    if release is None:return None
    if not isinstance(release,dict) or set(release)!={'from','to','prior'}:
        raise ValueError('Invalid release transition')
    old,new=version(release['from']),version(release['to'])
    if new<old:raise ValueError('Remix downgrade refused')
    prior=release['prior']
    if not isinstance(prior,dict) or set(prior)!={'id','manifest','upg','checks','backups','nonce','policy'}:
        raise ValueError('Incomplete previous handoff')
    if not re.fullmatch('[0-9a-f]{16}',prior['id']) or prior['id']==profile['id']:
        raise ValueError('Invalid/reused transaction ID')
    if prior['policy'] not in ('full','explicit-skip'):raise ValueError('Unknown previous backup policy')
    for key in ('manifest','upg','checks','backups','nonce'):
        if not re.fullmatch('[0-9a-f]{64}',prior[key]):raise ValueError('Invalid previous '+key)
    return 'repair' if old==new else 'upgrade'

def evidence(profile):
    transition(profile)
    p=profile['release']['prior']
    request='RX1\n{id}\n{nonce}\n{policy}\n{usb}\n{upg}\n'.format(usb=profile['usb_serial_sha256'],**p)
    result='RXR1\n{id}\n{nonce}\nverified\n{manifest}\n'.format(**p)
    pending='RXP1\n{id}\n{nonce}\n{manifest}\n{checks}\n'.format(**p)
    return {'request.txt':request,'result.txt':result,'host-confirmed.txt':result,
            'state':'committed\n','system-backup-policy':p['policy']+'\n','pending':pending,
            'boot.sha256':profile['normal']['/emmc@bootimg']+'\n'}

def digest(text):return hashlib.sha256(text.encode('ascii')).hexdigest()

def prior_from_verified(previous,version_from,version_to,profile,tx,private):
    """Read a local snapshot. Never derive identity from a USB filename."""
    import native_recovery as native
    import json
    previous=Path(previous);tx=Path(tx);private=Path(private)
    meta=native.verify_built_package(previous)
    raw=(previous/'manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=meta['manifest_sha256']:raise ValueError('Prior manifest changed')
    m=json.loads(raw);old=m['profile']
    for k in ('device_sha256','usb_serial_sha256','model_id','installed_receipt_sha256'):
        if profile[k]!=old[k]:raise ValueError('Predecessor device mismatch')
    if old.get('release') and old['release']['to']!=version_from:raise ValueError('Prior version mismatch')
    if old['normal']!=profile['normal'] or old['recovery']!=profile['recovery']:
        raise ValueError('Changed firmware interfaces require separate review')
    def read(root,name):
        path=root/name
        if root.is_symlink() or path.is_symlink() or not path.is_file() or path.stat().st_size>4194304:
            raise ValueError('Missing or unsafe prior evidence: '+name)
        return path.read_bytes()
    req=read(tx,'request.txt').decode('ascii').splitlines()
    if len(req)!=6:raise ValueError('Malformed RX1')
    checks=next(row['after'] for row in m['files'] if row['path'].endswith('/firmware-checksums.sha256'))
    backups=read(private,'backups.sha256')
    base=native.backup_checks(old,m['files']).encode()
    if req[3]=='full':
        suffix=b'  /contents/RX'+old['id'].encode()+b'/system-before.img\n'
        if not re.fullmatch(b'[0-9a-f]{64}'+re.escape(suffix),backups[len(base):]):
            raise ValueError('Missing prior system backup record')
    elif backups!=base:raise ValueError('Prior backup policy mismatch')
    if not backups.startswith(base):raise ValueError('Changed prior backup inventory')
    release={'from':version_from,'to':version_to,'prior':dict(id=old['id'],manifest=meta['manifest_sha256'],
             upg=meta['upg_sha256'],checks=checks,backups=hashlib.sha256(backups).hexdigest(),nonce=req[2],policy=req[3])}
    for name,text in evidence(dict(profile,release=release)).items():
        if read(private if name in ('pending','boot.sha256') else tx,name)!=text.encode():
            raise ValueError('Unverified predecessor: '+name)
    return release

def request_name(profile):
    return 'ZX300-Remix.request'+('.'+profile['id'] if transition(profile) else '')

def prior_guard(profile):
    p=profile['release']['prior']
    old='/contents/RX'+p['id']
    archive='/data/zx300-remix-verified-'+p['id']
    lines=['old='+old,'archive='+archive,'live=/data/zx300-remix-native',
           'test -d "$old"','test ! -L "$old"','test ! -L "$live"','test ! -L "$archive"',
           'previous=$live','if test -e "$archive"; then',' test -d "$TX"',' previous=$archive','fi',
           'test -d "$previous"',
           'for file in "$previous"/* "$previous"/.[!.]* "$previous"/..?*; do',
           ' test ! -L "$file"',' if test ! -e "$file"; then continue; fi',
           ' case "$file" in */pending|*/boot.sha256|*/backups.sha256) :;; *) exit 38;; esac','done']
    paths={name:digest(text) for name,text in evidence(profile).items()}
    paths['backups.sha256']=p['backups']
    for name,h in paths.items():
        root='$previous' if name in ('pending','boot.sha256','backups.sha256') else '$old'
        lines.extend([f'test -f "{root}/{name}"',f'test ! -L "{root}/{name}"',
                      f'test "$($B sha256sum "{root}/{name}" | $B cut -d \' \' -f1)" = {h}'])
    lines.extend(['test ! -L "$old/backup"','test -d "$old/backup"',
                  'while read -r h file; do',' test -f "$file"',' test ! -L "$file"',
                  'done < "$previous/backups.sha256"',
                  '$B sha256sum -c "$previous/backups.sha256" >/dev/null'])
    return '\n'.join(lines)+'\n'

def chain(profile,head,owner,history):
    if not transition(profile):return head,owner,history
    # Only the exact authenticated predecessor may move. Preserve it intact
    # under a unique name on the same filesystem, after the file commit.
    history=history.replace('if test "$d" = "$TX"', 'if test "$d" = "$archive" || test "$d" = "$REQUEST" || test "$d" = "$TX"')
    owner=prior_guard(profile)+'if test "$previous" = "$archive"; then\n'+owner+'fi\n'
    head=head.replace('test ! -e /data/zx300-remix-native\n','test "$previous" = "$live"\n')
    head=head.replace('$B mkdir /data/zx300-remix-native\n',
        'test ! -e "$archive"\ntest ! -L "$archive"\n$B mv "$live" "$archive"\n$B sync\n$B mkdir /data/zx300-remix-native\n')
    return head,owner,history
