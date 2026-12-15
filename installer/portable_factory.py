"""First installation on a recognized Sony 2.02 player with no prior records.

Only the physical WALKMAN internal volume participates. The application phase
has its own new receipt, not a historical installation or a restore witness.
"""
from pathlib import Path
import secrets
import stat
import time
import uuid

from first_install.archive import file_sha
from first_install.layout import WAMPY_SHA256
from portable_deploy import _first_bytes, FIRST_RESERVE
from inspect_distribution_device import plain_directory, plain_stat, MAX_ROOT_ENTRIES
from portable_contract import (APP, BUNDLE, INVENTORY, MIB, MODEL, RECOVERY,
                               SONY_ORIGINALS, STOCK, TARGET, canonical, need, sha, token, model_info)
from portable_package import plan, read_upstream, write_new
import portable_windows as windows
import sony_upg
import stock_bootstrap

LOCKFILE='.zx300-native-update.lock'
SETUP='.zx300-remix-setup-token'
CONFLICT='检测到已有安装、备份或未完成的更新。请保留全部记录，不可按新机首装。'


def check_root(root, ident=None):
    """Refuse known and unrecognized transaction names, including empty ones."""
    plain_directory(root)
    allowed=set() if ident is None else {LOCKFILE,SETUP,'ZX300-FIRST-'+token(ident,16)}
    for index,path in enumerate(root.iterdir()):
        need(index<MAX_ROOT_ENTRIES, '内部存储根目录项目过多，无法核对。')
        meta=plain_stat(path)
        name=path.name.casefold()
        if name=='userdata.tar.gz':
            need(stat.S_ISREG(meta.st_mode),CONFLICT)
            continue
        if path.name in allowed:
            allowed.remove(path.name)
            continue
        need(not name.startswith(('rx','zx300-', '.zx300-', 'remixdev-', 'nw_wm_fw.upg',
                                  '.wiliwili-zx300','.astrapod-zx300','zx300_remix_'))
             and name not in ('cfw','userdata','steps'),CONFLICT)
    need(not allowed, '首次安装的暂存记录已变化。')


def budget(manifest,allocation,policy):
    cost=plan(manifest,allocation,policy)
    # Independent first-install originals + Sony files and FAT directory entries.
    cost['application']+=FIRST_RESERVE
    cost['bootstrap']+=4*MIB
    cost['required']+=FIRST_RESERVE+4*MIB
    return cost


def image_for(root,source):
    boot=root/'installer/bootstrap'
    raw=read_upstream(root/'bundle/nw-zx300.tar.gz')
    image,_,script=stock_bootstrap.build(
        raw,(boot/'run-stock.sh').read_bytes(),(boot/'enable-adb.sh').read_bytes(),
        identity=source['id'],device_sha256=source['device_sha256'],recovery=RECOVERY,
        stock=STOCK,history={},system_backup=source['policy']=='full',factory=source)
    entries=sony_upg.unpack(image)
    need(len(entries)==11 and entries[0].rstrip(b'\0')==script.encode())
    need(sony_upg.pack(entries)==image and len(image)<32*MIB)
    return image


def prepare(root,manifest,media,policy):
    model_info(media['model'])
    need(policy in ('full','explicit-skip'))
    check_root(media['selection'][1])
    amount=budget(manifest,media['allocation'],policy)
    ident=secrets.token_hex(8)
    source=dict(id=ident,nonce=secrets.token_hex(32),policy=policy,model_id=media['model'],
                device_sha256=token(media['device_sha256']),usb_serial_sha256=token(media['usb_serial_sha256']))
    tag=time.strftime('%Y%m%d-%H%M%S',time.gmtime())+'-'+secrets.token_hex(4)
    receipt=dict(schema=2,transaction=tag,model_id=source['model_id'],device_sha256=source['device_sha256'],
                 bundle_sha256=BUNDLE,backup='/contents/ZX300-Remix-Backups/'+tag,
                 originals=dict(wampy=WAMPY_SHA256,appcfg=STOCK[APP]))
    profile=application_profile(source,receipt)
    image=image_for(root,source)
    proof=dict(schema=1,route='factory',source=source,receipt=receipt,system_backup=policy,
               bundle=BUNDLE,inventory=INVENTORY,version=TARGET,upg=sha(image))
    state=dict(id=ident,nonce=source['nonce'],upg=proof['upg'],manifest=sha(canonical(proof)),
               policy=policy,application=amount['application'],target=TARGET,parent=None,
               source='factory',boot=None)
    facts=dict(model=source['model_id'],battery=None,transactions=0,free=media['free'],
               allocation=media['allocation'],source='factory')
    return dict(same=False,record=dict(profile=profile,receipt=receipt),prior=None,profile=profile,
                image=image,proof=proof,state=state,budget=amount,facts=facts,media=media)


def application_profile(source,receipt):
    model_info(source['model_id'])
    need(receipt['device_sha256']==source['device_sha256'] and receipt['model_id']==source['model_id'],
         '首装回执的设备或机型不一致')
    return dict(device_sha256=source['device_sha256'],usb_serial_sha256=source['usb_serial_sha256'],
                model_id=source['model_id'],history_schema=2,system_bytes=838860800,recovery=RECOVERY,
                installed_receipt_sha256=sha(_first_bytes(receipt,STOCK[APP])))


def recover(root,device,state,proof):
    """Reproduce the exact original UPG and proof. Never use them for a second transfer."""
    need(state['source']=='factory' and state['parent'] is None and state['boot'] is None)
    need(state['target']==TARGET and sha(canonical(proof))==state['manifest'])
    source=proof['source']
    model_info(source['model_id'])
    need(source==dict(id=token(state['id'],16),nonce=token(state['nonce']),policy=state['policy'],
                      device_sha256=token(device),usb_serial_sha256=token(source['usb_serial_sha256']),
                      model_id=source['model_id']))
    receipt=proof['receipt']
    profile=application_profile(source,receipt)
    need(proof==dict(schema=1,route='factory',source=source,receipt=receipt,system_backup=state['policy'],
                     bundle=BUNDLE,inventory=INVENTORY,version=TARGET,upg=token(state['upg'])))
    need(sha(image_for(root,source))==state['upg'])
    return dict(profile=profile,receipt=receipt)


def recheck(tool,media,required,*,pristine):
    current=windows.first_volume(tool,pristine=pristine)
    need(all(current[key]==media[key] for key in
             ('selection','model','device_sha256','usb_serial_sha256','allocation','total')),
         'WALKMAN 身份或内部存储发生变化，已停止。')
    model_info(current['model'])
    need(current['free']>=required,'内部存储可用空间不足，SD 卡空间不能用于首装。')
    return current['selection']


def stage(tool,media,ident,nonce,image,digest,required):
    """Create exclusively on verified internal storage, never overwrite on retry."""
    token(ident,16)
    token(nonce)
    need(sha(image)==token(digest))
    drive,root,_=recheck(tool,media,required,pristine=True)
    check_root(root)
    tx=root/('ZX300-FIRST-'+ident)
    tx.mkdir()
    write_new(root/LOCKFILE,b'')
    write_new(root/SETUP,nonce.encode('ascii'))
    write_new(tx/'challenge',nonce.encode('ascii'))
    write_new(tx/'bootstrap.UPG',image)
    windows.flush(drive)
    recheck(tool,media,required-len(image)-4*MIB,pristine=False)
    check_root(root,ident)
    plain_directory(tx)
    need({p.name for p in tx.iterdir()}=={'challenge','bootstrap.UPG'})
    windows.match(root/LOCKFILE,sha(b''))
    windows.match(root/SETUP,sha(nonce.encode('ascii')))
    windows.match(tx/'challenge',sha(nonce.encode('ascii')))
    windows.match(tx/'bootstrap.UPG',digest)


def inspect_bootstrap(d,initial,state):
    """Bind real first-stage stock backups before any application changes."""
    ident=token(state['id'],16)
    need(initial=='/contents/ZX300-FIRST-'+ident and state['source']=='factory'
         and state['parent'] is None and state['boot'] is None)
    d.shell('for f in /data/zx300-* /data/rockbox-zx300 /data/wiliwili-zx300 '
            '/contents/RX* /contents/.zx300-* /contents/ZX300-* /contents/RemixDev-*; do\n'
            ' case "$f" in '+initial+'|/contents/.zx300-native-update.lock|/contents/'+SETUP+'|'
            '/contents/ZX300-Remix-Bootstrap-Backup) continue;; esac\n'
            ' test ! -e "$f"; test ! -L "$f"\ndone\n'
            'test ! -L '+initial+'/sony-before\ntest -d '+initial+'/sony-before')
    need(d.digest('/contents/'+SETUP)==sha(token(state['nonce']).encode('ascii')))
    raw=d.raw('$B cat '+initial+'/first-boot-id')
    boot=raw.decode('ascii').strip()
    need(raw==(boot+'\n').encode() and str(uuid.UUID(boot))==boot and uuid.UUID(boot).int)
    state['boot']=boot
    for name,h in SONY_ORIGINALS.items():
        need(d.digest(initial+'/sony-before/'+Path(name).name)==h,'首次安装的 Sony 原件备份不匹配。')


def save_originals(d,work,initial):
    dest=work/'sony-before'
    dest.mkdir()
    for name,h in SONY_ORIGINALS.items():
        local=dest/Path(name).name
        remote=initial+'/sony-before/'+local.name
        need(d.digest(remote)==h,'首次安装的 Sony 原件备份不匹配。')
        d.pull(remote,local)
        need(file_sha(local)==h)
    write_new(dest/'checks.json',canonical(SONY_ORIGINALS))
