"""Fixed platform inode retention. No device calls except explicit read helpers."""
import hashlib
import json
import re

PATH='system/vendor/sony/plugins/platforms/libqeglfs.so'
POLICY='ZXP-RETAIN1'
RECORD='ZXP-INODE1'
LOCAL='platform-inodes'


def need(ok,msg='Invalid fixed retained-plugin proof'):
    if not ok:raise ValueError(msg)


def node(value):
    need(type(value) is dict and set(value)=={'schema','device','inode'} and value['schema']==POLICY)
    need(all(type(value[k]) is int and 0<value[k]<2**64 for k in ('device','inode')))
    return value


def read_before(u,d,digest):
    p='/'+PATH
    raw=d.shell('\n'.join(['test -f '+p,'test ! -L '+p,u.hash_guard(p,digest),
        'retained_before=$($B stat -c %d:%i:%s:%a:%u:%g:%h '+p+')',u.hash_guard(p,digest),
        'test "$retained_before" = "$($B stat -c %d:%i:%s:%a:%u:%g:%h '+p+')"',
        '$B printf %s "$retained_before"']))
    values=raw.split(':');need(len(values)==7 and all(re.fullmatch('[0-9]+',v) for v in values))
    dev,ino,size,mode,uid,gid,links=values
    item=dict(sha256=digest,size=int(size),mode=int(mode,8),uid=int(uid),gid=int(gid),nlink=int(links))
    u.source_platform.metadata(item)
    return item,node(dict(schema=POLICY,device=int(dev),inode=int(ino)))


def engine_id(rows):return hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()


def record_bytes(ident,pending,rows,value,device,inode):
    before=node(value['retained']);need(type(device) is int and device==before['device'])
    need(type(inode) is int and 0<inode<2**64 and inode!=before['inode'])
    fields=[RECORD,ident,pending,engine_id(rows),str(before['device']),str(before['inode']),
            str(device),str(inode),value['before']['sha256'],value['after']['sha256']]
    return (' '.join(fields)+'\n').encode('ascii')


def parse(raw,ident,pending,rows,value):
    need(type(raw) is bytes and 0<len(raw)<=512)
    try:fields=raw.decode('ascii').strip().split(' ')
    except UnicodeError:raise ValueError('Invalid inode witness') from None
    need(len(fields)==10 and all(re.fullmatch('[1-9][0-9]*',fields[i]) for i in (4,5,6,7)))
    device,inode=int(fields[6]),int(fields[7])
    need(raw==record_bytes(ident,pending,rows,value,device,inode),'Changed/noncanonical inode witness')
    return dict(schema=RECORD,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),device=device,inode=inode)


def local(u,work,meta,required=False):
    path=work/LOCAL
    if not path.exists() and not path.is_symlink():
        need(not required,'Missing retained inode witness');return None
    return parse(u.readfile(path),meta['id'],meta['pending'],meta['rows'],meta['platform_transition'])


def linked(u,source,value):
    proof=source.get('platform_inodes')
    need(type(proof) is dict and set(proof)=={'schema','bytes','sha256','device','inode'})
    raw=record_bytes(source['id'],source['pending'],source['rows'],value,proof['device'],proof['inode'])
    need(parse(raw,source['id'],source['pending'],source['rows'],value)==proof)
    return proof


def initial(u,value,ident):
    original=node(value['retained']);_,_,tx=u.paths(ident)
    return '\n'.join(['test ! -e '+tx,'test ! -L '+tx,
        u.source_platform.stat_guard(u,'/'+PATH,value['before']),
        'test "$($B stat -c %d:%i /'+PATH+')" = '+str(original['device'])+':'+str(original['inode'])])


def definitions(ident,rows,pending,value,*,_verifier=False):
    before=node(value['retained'])
    need(re.fullmatch('[0-9a-f]{16}',ident))
    if _verifier:
        need(rows is None and pending is None)
        eid='$RI_VERIFY_ENGINE';pending='$RI_VERIFY_PENDING';suffix=''
    else:
        need(len(rows)==8 and rows[5]['path']==PATH and re.fullmatch('[0-9a-f]{64}',pending))
        eid=engine_id(rows);suffix=eid[:12]
    tx='/system/vendor/rockbox-zx300/source-'+ident
    vals={'ID':ident,'PENDING':pending,'ENGINE':eid,'TX':tx,'PATH':'/'+PATH,
          'PUB':'/'+PATH+'.rx-'+suffix,'DEV':str(before['device']),'INO':str(before['inode']),
          'OLD':value['before']['sha256'],'NEW':value['after']['sha256'],
          'OLDSIZE':str(value['before']['size']),'NEWSIZE':str(value['after']['size'])}
    text=r'''
RI_P=@PATH@
RI_O=@TX@/platform-original.inode
RI_N=@TX@/platform-candidate.inode
RI_A=@PUB@
RI_STAGE=@TX@/new@PATH@
RI_RECORD=@TX@/platform-inodes
ri_absent() { test ! -e "$1" && test ! -L "$1"; }
ri_item() {
 test -f "$1" && test ! -L "$1" || return 1
 test "$($B stat -c %d:%i:%s:%a:%u:%g:%h "$1")" = "$2:$3:$4:755:0:2000:$6" || return 1
 test "$($B sha256sum "$1" | $B cut -d ' ' -f1)" = "$5"
}
ri_old() { ri_item "$1" @DEV@ @INO@ @OLDSIZE@ @OLD@ "$2"; }
ri_new() { ri_item "$1" "$RI_NEW_DEV" "$RI_NEW_INO" @NEWSIZE@ @NEW@ "$2"; }
ri_record() {
 test -f "$RI_RECORD" && test ! -L "$RI_RECORD" || return 1
 test "$($B stat -c %a:%u:%h "$RI_RECORD")" = 600:0:1 || return 1
 test "$($B stat -c %s "$RI_RECORD")" -le 512 || return 1
 IFS=' ' read -r ri_magic ri_id ri_pending ri_engine ri_dev ri_ino RI_NEW_DEV RI_NEW_INO ri_old ri_new ri_extra < "$RI_RECORD" || return 1
 test -z "$ri_extra" && test "$ri_magic" = ZXP-INODE1 && test "$ri_id" = @ID@ || return 1
 test "$ri_pending" = @PENDING@ && test "$ri_engine" = @ENGINE@ || return 1
 test "$ri_dev:$ri_ino" = @DEV@:@INO@ && test "$RI_NEW_DEV" = @DEV@ || return 1
 case "$RI_NEW_INO" in ''|0*|*[!0-9]*) return 1;; esac
 test "$RI_NEW_INO" != @INO@ && test "$ri_old" = @OLD@ && test "$ri_new" = @NEW@ || return 1
 ri_line="ZXP-INODE1 @ID@ @PENDING@ @ENGINE@ @DEV@ @INO@ $RI_NEW_DEV $RI_NEW_INO @OLD@ @NEW@"
 test "$($B sha256sum "$RI_RECORD" | $B cut -d ' ' -f1)" = "$($B printf '%s\n' "$ri_line" | $B sha256sum | $B cut -d ' ' -f1)"
}
ri_partial() {
 if ri_absent "$RI_RECORD.part"; then return 0; fi
 test -f "$RI_RECORD.part" && test ! -L "$RI_RECORD.part" || return 1
 test "$($B stat -c %a:%u:%h "$RI_RECORD.part")" = 600:0:1 || return 1
 test "$($B stat -c %s "$RI_RECORD.part")" -le 512
}
ri_unpublished() {
 ri_absent "$RI_A" && ri_absent "$RI_N" || return 1
 if ri_absent "$RI_RECORD"; then ri_partial; return; fi
 ri_absent "$RI_RECORD.part" && ri_record && ri_new "$RI_STAGE" 1
}
ri_probe() {
 test -f "$RI_P" && test ! -L "$RI_P" || return 1
 if test "$($B stat -c %d:%i "$RI_P")" = @DEV@:@INO@; then
  if ri_absent "$RI_O"; then
   ri_old "$RI_P" 1 && ri_absent "$RI_A" || return 1
   if ri_absent "$RI_N"; then ri_unpublished || return 1; RI_PHASE=before; return 0; fi
   ri_record && ri_absent "$RI_RECORD.part" && ri_absent "$RI_STAGE" && ri_new "$RI_N" 1 || return 1
   RI_PHASE=rolled-back; return 0
  fi
  ri_old "$RI_P" 2 && ri_old "$RI_O" 2 || return 1
  if ri_absent "$RI_N"; then ri_unpublished || return 1; RI_PHASE=before-pinned; return 0; fi
  ri_record && ri_absent "$RI_RECORD.part" && ri_absent "$RI_STAGE" || return 1
  if ri_absent "$RI_A"; then ri_new "$RI_N" 1 || return 1; RI_PHASE=candidate-pinned; return 0; fi
  ri_new "$RI_N" 2 && ri_new "$RI_A" 2 || return 1
  RI_PHASE=publish-linked; return 0
 fi
 ri_record && ri_absent "$RI_RECORD.part" && ri_absent "$RI_A" && ri_absent "$RI_STAGE" || return 1
 ri_old "$RI_O" 1 && ri_new "$RI_P" 2 && ri_new "$RI_N" 2 || return 1
 RI_PHASE=committed
}
ri_before() { ri_probe || return 1; case "$RI_PHASE" in before|rolled-back) return 0;; *) return 1;; esac; }
ri_after() { ri_probe || return 1; test "$RI_PHASE" = committed; }
ri_publish() {
 ri_probe && test "$RI_PHASE" = before || return 1
 ri_absent "$RI_RECORD" && ri_absent "$RI_RECORD.part" || return 1
 $B ln "$RI_P" "$RI_O" || return 1
 $B sync || return 1
 ri_probe && test "$RI_PHASE" = before-pinned || return 1
 # RI_CHECKPOINT old-pinned
 test -f "$RI_STAGE" && test ! -L "$RI_STAGE" || return 1
 $B chown 0:2000 "$RI_STAGE" && $B chmod 755 "$RI_STAGE" || return 1
 RI_NEW_DEV=$($B stat -c %d "$RI_STAGE") || return 1
 RI_NEW_INO=$($B stat -c %i "$RI_STAGE") || return 1
 test "$RI_NEW_DEV" = @DEV@ && test "$RI_NEW_INO" != @INO@ || return 1
 ri_new "$RI_STAGE" 1 || return 1
 ri_line="ZXP-INODE1 @ID@ @PENDING@ @ENGINE@ @DEV@ @INO@ $RI_NEW_DEV $RI_NEW_INO @OLD@ @NEW@"
 (umask 077; set -C; $B printf '%s\n' "$ri_line" > "$RI_RECORD.part") || return 1
 $B chmod 600 "$RI_RECORD.part" && $B sync || return 1
 $B mv "$RI_RECORD.part" "$RI_RECORD" && $B sync || return 1
 ri_record && ri_new "$RI_STAGE" 1 || return 1
 # RI_CHECKPOINT witness-written
 $B mv "$RI_STAGE" "$RI_N" && $B sync || return 1
 ri_probe && test "$RI_PHASE" = candidate-pinned || return 1
 # RI_CHECKPOINT candidate-pinned
 $B ln "$RI_N" "$RI_A" && $B sync || return 1
 ri_probe && test "$RI_PHASE" = publish-linked || return 1
 # RI_CHECKPOINT publish-linked
 $B mv "$RI_A" "$RI_P" && $B sync || return 1
 ri_after || return 1
 # RI_CHECKPOINT published
}
ri_restore() {
 ri_probe || return 1
 case "$RI_PHASE" in
  committed) $B mv "$RI_O" "$RI_P" && $B sync || return 1;;
  publish-linked)
   $B rm "$RI_A" && $B sync || return 1
   ri_probe && test "$RI_PHASE" = candidate-pinned || return 1
   # RI_CHECKPOINT alias-dropped
   $B rm "$RI_O" && $B sync || return 1;;
  candidate-pinned|before-pinned) $B rm "$RI_O" && $B sync || return 1;;
  before|rolled-back) :;;
  *) return 1;;
 esac
 ri_before || return 1
 # RI_CHECKPOINT restored
}
'''
    for key,val in vals.items():text=text.replace('@'+key+'@',val)
    need('@' not in text)
    if _verifier:
        prefix='\n'.join(['test -f '+tx+'/engine-id','test ! -L '+tx+'/engine-id',
            'test "$($B stat -c %a:%u:%h '+tx+'/engine-id)" = 600:0:1',
            'RI_VERIFY_ENGINE=$($B cat '+tx+'/engine-id)',
            'test "${#RI_VERIFY_ENGINE}" = 64',
            'case "$RI_VERIFY_ENGINE" in *[!0-9a-f]*) exit 52;; esac',
            'RI_VERIFY_PENDING=$($B sha256sum /data/zx300-remix-source-'+ident+'/pending | $B cut -d " " -f1)',
            'test "${#RI_VERIFY_PENDING}" = 64',
            'case "$RI_VERIFY_PENDING" in *[!0-9a-f]*) exit 52;; esac'])+'\n'
        # The verifier cannot embed its own final rows hash. It validates the
        # canonical pending (the existing verifier does that first), current
        # engine record and inode witness; the host additionally pins all three
        # to the full immutable plan and the captured runtime witness.
        text=prefix+text.replace('RI_A=/'+PATH+'.rx-\n',
            'RI_A=/'+PATH+'.rx-$($B printf %s "$RI_VERIFY_ENGINE" | $B cut -c 1-12)\n')
    return text


def verifier_definitions(ident,value):
    return definitions(ident,None,None,value,_verifier=True)


def committed_guard(u,value,ident,rows,pending,proof=None):
    code=definitions(ident,rows,pending,value)+'\nri_after'
    if proof:
        expected=record_bytes(ident,pending,rows,value,proof['device'],proof['inode'])
        need(parse(expected,ident,pending,rows,value)==proof)
        code+='\n'+u.hash_guard(u.paths(ident)[2]+'/platform-inodes',proof['sha256'])
    return code


def capture(u,d,work,meta,rollback):
    value=meta['platform_transition'];tx=u.paths(meta['id'])[2]
    guard=definitions(meta['id'],meta['rows'],meta['pending'],value)+('\nri_before' if rollback else '\nri_after')
    if rollback:
        raw=d.raw(guard+'\nif ! ri_absent "$RI_RECORD"; then ri_record; $B cat "$RI_RECORD"; fi')
        if not raw:
            need(local(u,work,meta) is None,'Existing inode witness disappeared');return
    else:raw=d.raw(guard+'\n$B cat "$RI_RECORD"')
    parse(raw,meta['id'],meta['pending'],meta['rows'],value)
    u.marker(work,LOCAL,raw)
