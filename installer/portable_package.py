"""Offline material preparation for a verified restoration or later upgrade."""
import io
import json
import os
from pathlib import Path
import shutil
import tarfile

from first_install.archive import file_sha
from portable_contract import (BUNDLE, INVENTORY, MIB, MODEL, RECOVERY, STOCK, TARGET,
                               canonical, model_info, need, sha, token)
from portable_deploy import space_required
import stock_bootstrap
import sony_upg

BOOTSTRAP_TAR = '0d4781a89cbb9a7b0b7eb209bb2d4200d3e3bd3b83915d8608d16654ed15fe31'
SONY_FILES = {
    'SoftwareUpdateTool.exe':'d79d6bbb8d6e743ff84c92e26bfe0541b12abef6bac3258910aee18465a5673f',
    'Data/App/WmFwUpdater.dll':'789d5df53f2bc9b8170518aa1bce83c292a35310dda4bda82e7e54e8e401250b'}
UPG='Data/Device/NW_WM_FW.UPG'


def write_new(path, data):
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    need(file_sha(path)==sha(data))


def read_upstream(path):
    need(not path.is_symlink() and file_sha(path)==BOOTSTRAP_TAR)
    with tarfile.open(path,'r:gz') as src:
        members=src.getmembers()
        need(len(members)==1 and members[0].isfile() and members[0].name=='NW_WM_FW.UPG'
             and members[0].size==31994064)
        raw=src.extractfile(members[0]).read()
    need(sha(raw)==stock_bootstrap.SOURCE_SHA)
    return raw


def plan(manifest,allocation,policy):
    need(policy in ('full','explicit-skip'))
    # Keep bootstrap UPG, generated image, both sets of temporary unpacked
    # files, original boot, and the boot copy checked by the RX verifier.
    # Last measured bootstrap tree was 138.38 MiB on a 32 KiB cluster volume.
    # Budget an additional 32 MiB for the root file and 32 MiB for expansion.
    budget = dict(application=space_required(manifest, allocation),
                  bootstrap=208*MIB, boot_copies=32*MIB,
                  system=838860800 if policy=='full' else 0)
    return dict(budget, required=sum(budget.values()))


def prepare_reinstall(root, record, ident, challenge, policy):
    need(policy in ('full','explicit-skip'))
    model=record['profile']['model_id']
    model_info(model)
    token(ident,16)
    token(challenge)
    record=dict(record,challenge=challenge,system_backup=policy)
    boot=root/'installer/bootstrap'
    raw=read_upstream(root/'bundle/nw-zx300.tar.gz')
    image,_,script=stock_bootstrap.build(raw,(boot/'run-stock.sh').read_bytes(),
                (boot/'enable-adb.sh').read_bytes(), identity=ident,
                device_sha256=record['profile']['device_sha256'], recovery=RECOVERY, stock=STOCK,
                history={}, system_backup=policy=='full', restored=record)
    entries=sony_upg.unpack(image)
    need(len(entries)==11 and entries[0].rstrip(b'\0')==script.encode())
    need(sony_upg.pack(entries)==image and len(image)<32*MIB)
    proof=dict(schema=1,route='restored-stock',model=model,id=ident,
               stock_verification=record['verification_sha256'],history=record['history_sha256'],
               previous=record['journal']['prior'],restore=record['journal']['id'],
               challenge_sha256=sha(challenge.encode()),system_backup=policy,
               bundle=BUNDLE, inventory=INVENTORY, version=TARGET, upg=sha(image))
    return image,proof


def sony_copy(root, target, image, expected,model=MODEL):
    """Copy only protected, public Sony files. Preserve version and protocol.
    Select one product matching the physical target at runtime.
    """
    product=model_info(model)['name']
    need(sha(image)==token(expected))
    target.mkdir(mode=0o700)
    hashes={}
    for source in [root/'SoftwareUpdateTool.exe']+sorted((root/'Data').rglob('*')):
        if source.is_dir():
            continue
        name=source.relative_to(root).as_posix()
        need(not source.is_symlink() and name!=UPG)
        data=source.read_bytes()
        if name in SONY_FILES:
            need(sha(data)==SONY_FILES[name])
        if name=='Data/Device/SWUpdate.xml':
            import xml.etree.ElementTree as ET
            doc=ET.fromstring(data)
            need(doc.findtext('Common/Version')=='2.02' and
                 doc.findtext('Common/SWPackageWritePathName')=='\\NW_WM_FW.UPG')
            group=doc.find('Devices')
            need(group is not None)
            for child in list(group):
                if child.findtext('DevicePropertyProductInfo')!=product:
                    group.remove(child)
            need(len(group)==4 and all(child.tag=='Device' and
                 child.findtext('DevicePropertyProductInfo')==product for child in group))
            data=ET.tostring(doc,encoding='iso-8859-1',xml_declaration=True)
        dest=target/name
        dest.parent.mkdir(exist_ok=True, parents=True)
        write_new(dest,data)
        hashes[name]=sha(data)
    need(set(SONY_FILES)<=hashes.keys() and len(hashes)==17)
    write_new(target/UPG,image)
    hashes[UPG]=expected
    return hashes


def check_tree(target,hashes):
    for item in target.rglob('*'):
        need(not item.is_symlink() and not (getattr(item.lstat(),'st_file_attributes',0)&1024))
    need({p.relative_to(target).as_posix():file_sha(p) for p in target.rglob('*') if p.is_file()}==hashes)
