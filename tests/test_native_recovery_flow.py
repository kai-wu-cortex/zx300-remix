"""Execute the complete generated wrapper against ordinary host fixture files.

mount, NVP, fwpchk and UID are simulated. This is not a recovery-boot or physical
power-loss test. No path in the executed scripts names a real device partition.
"""
import hashlib
import io
import json
import re
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'installer')]
import native_recovery as recovery
from firmware_payload import split_archive
from standalone_transaction import script

def sha(data):return hashlib.sha256(data).hexdigest()
def unix(path):return '/'+path.as_posix()[0].lower()+path.as_posix()[2:]

class RecoveryFlow(unittest.TestCase):
    def run_case(self,fault):
        with tempfile.TemporaryDirectory(prefix='rx-fixture-flow-') as tmp:
            root=Path(tmp);device=root/'device';tx=root/'contents'/('RX'+'a'*16)
            mapping={p:unix(root/(('device'+p) if p=='/system' else p.lstrip('/')))
                     for p in ('/system','/contents','/data','/proc','/sys','/bin','/xbin','/install_update_script')}
            def mapped(text):
                # One pass over absolute roots: never remap /bin inside an
                # already mapped /system/bin, and include shell delimiters.
                pattern=r'''(?<![A-Za-z0-9_./-])/(system|contents|data|proc|sys|bin|xbin|install_update_script)(?=/|[\s;"')])'''
                result=re.sub(pattern,lambda m:mapping['/'+m.group(1)],text)
                result=re.sub(r'(?<![A-Za-z0-9_./-])/emmc@',unix(root)+'/emmc@',result)
                self.assertIsNone(re.search(pattern,result),'Unmapped absolute root in fixture')
                return result
            def put(path,data):
                p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return p
            def physical(path):
                return root/(('device'+path) if path.startswith('/system/') else path.lstrip('/'))
            for directory in ('contents','data','device/system','proc/sys/kernel/random','sys/class/power_supply/battery','xbin','bin'):
                (root/directory).mkdir(parents=True,exist_ok=True)
            bb=put(root/'xbin/busybox',b'#!/bin/sh\ncase "$1" in id) echo 0;exit 0;; mount|umount|sync|flock|pidof) exit 0;; df) echo "disk 10000000 0 5000000 0 fixture";exit 0;; esac\nexec "$@"\n')
            put(root/'bin/nvpflag',b'#!/bin/sh\nif test "$1" = -x; then echo 0x70555766; fi\n')
            put(root/'bin/nvpstr',b'#!/bin/sh\necho NW_WM_FW\n')
            put(root/'bin/fwpchk',('#!/bin/sh\nindex=${3#-}\ncp "'+unix(root)+'/entries/$index" "$4"\n').encode())
            put(root/'proc/cmdline',b'icx_pm_helper.icx_modelid=0x23000004 androidboot.serialno=TESTSERIAL\n')
            put(root/'proc/mounts',b'')
            put(root/'proc/sys/kernel/random/boot_id',b'recovery-boot\n')
            put(root/'sys/class/power_supply/battery/capacity',b'100\n')
            for path in recovery.RECOVERY_REQUIRED|recovery.NORMAL_REQUIRED:
                file=physical(path)
                if not file.exists():put(file,b'fixture interface '+path.encode())
            put(root/'emmc@bootimg',b'\0'*16777216)
            put(root/'data/zx300-remix-first/complete',b'complete\n')
            receipt=put(root/'data/zx300-remix-first/receipt.json',b'old receipt\n')
            put(root/'contents/ZX300-KEEP/state',b'old-state\n')
            launcher='system/vendor/rockbox-zx300/launcher'
            checksum='system/vendor/rockbox-zx300/firmware-checksums.sha256'
            put(device/launcher,b'old')
            kept='system/vendor/rockbox-zx300/retained.txt'
            put(device/kept,b'kept')
            files=[dict(path=launcher,before=sha(b'old'),before_size=3,after=sha(b'new'),size=3,mode=0o755),
                   dict(path=checksum,before=None,after=sha(b'fixture checks\n'),size=15,mode=0o644),
                   dict(path=kept,before=sha(b'kept'),after=sha(b'kept'),size=4,mode=0o644,before_mode=0o644)]
            archive=root/'payload.tar.gz'
            with tarfile.open(archive,'w:gz') as tar:
                for path,data in [('manifest.json',b'{}'),('payload/'+launcher,b'new'),('payload/'+checksum,b'fixture checks\n')]:
                    member=tarfile.TarInfo(path);member.size=len(data);member.mode=0o755 if path.endswith('/launcher') else 0o644
                    tar.addfile(member,io.BytesIO(data))
            chunks,spec=split_archive(archive)
            txs=unix(tx)
            engine=script(recovery.install_files(files),root=unix(device),transaction=txs,checkpoint='write-0' if fault=='interrupted' else None)
            rollback=script(recovery.install_files(files),root=unix(device),transaction=txs,rollback=True)
            engine=engine.replace('B=/xbin/busybox','B='+unix(bb)).encode()
            rollback=rollback.replace('B=/xbin/busybox','B='+unix(bb)).encode()
            for index,data in [(2,engine),(3,rollback)]+list(enumerate(chunks,4)):
                put(root/'entries'/str(index),data.ljust((len(data)+4095)//4096*4096,b'\0'))
            upg=put(root/'contents/NW_WM_FW.UPG',b'container fixture')
            put(root/'contents/ZX300-Remix.request',('RX1\n'+'a'*16+'\n'+'b'*64+'\nexplicit-skip\n'+sha(b'TESTSERIAL')+'\n'+sha(upg.read_bytes())+'\n').encode())
            history='B='+unix(bb)+'\nTX='+txs+'\n'+mapped(recovery.HISTORY_NATIVE)
            if fault.startswith('prior:'):
                old=root/'contents'/('RX'+'d'*16)
                prior=root/'data/zx300-remix-native'
                backup=put(old/'backup/0',b'original')
                backups=(sha(b'original')+'  '+unix(backup)+'\n').encode()
                put(prior/'backups.sha256',backups)
                release={'from':'0.5.7','to':'0.5.8','prior':dict(id='d'*16,nonce='e'*64,
                         manifest='1'*64,upg='2'*64,checks='3'*64,policy='explicit-skip',backups=sha(backups))}
                from remix_release import evidence
                evidence_rows=evidence(dict(release=release,id='a'*16,usb_serial_sha256=sha(b'TESTSERIAL'),
                                             normal={'/emmc@bootimg':sha(physical('/emmc@bootimg').read_bytes())}))
                for name,text in evidence_rows.items():
                    put((prior if name in ('pending','boot.sha256') else old)/name,text.encode())
                request=root/'contents/ZX300-Remix.request'
                request.rename(request.with_name(request.name+'.'+'a'*16))
                put(request,evidence_rows['request.txt'].encode())
                history=history.replace('if test "$d" = "$TX"','if test "$d" = "'+unix(request)+'.'+'a'*16+'" || test "$d" = "$TX"')
                put(root/'contents/MUSIC/keep.mp3',b'my music')
            history_file=put(root/'history.sh',history.encode())
            history_result=subprocess.run(['C:/Program Files/Git/bin/bash.exe',str(history_file)],capture_output=True,check=True,timeout=20)
            p=dict(id='a'*16,model_id='0x23000004',device_sha256=sha(b'TESTSERIAL'),usb_serial_sha256=sha(b'TESTSERIAL'),
                   recovery={path:sha(physical(path).read_bytes()) for path in recovery.RECOVERY_REQUIRED},
                   normal={path:sha(physical(path).read_bytes()) for path in recovery.NORMAL_REQUIRED},
                   history_sha256=sha(history_result.stdout),history_schema=2,
                   installed_receipt_sha256=sha(receipt.read_bytes()),system_bytes=838860800,
                   space_skip_bytes=2500*1024*1024,space_full_bytes=3500*1024*1024)
            if fault.startswith('prior:'):
                p['release']=release
                if fault=='prior:ack':put(old/'host-confirmed.txt',b'bad')
                if fault=='prior:backup':put(backup,b'changed')
                if fault=='prior:pending':put(prior/'pending',b'incomplete')
            code=mapped(recovery.wrapper(p,files,spec,engine,rollback,'c'*64,files[1]['after']))
            # NTFS permissions do not model device POSIX modes; provide only
            # this stat field in the host adapter, retaining real hashes/sizes.
            bb.write_bytes(bb.read_bytes().replace(b'exec "$@"',b'if test "$1" = stat && test "$3" = %a; then echo 644;exit 0;fi\nexec "$@"'))
            # Adapter bytes are an authenticated interface, regenerate guards.
            old_bb_hash=p['recovery']['/xbin/busybox']
            code=code.replace(old_bb_hash,sha(bb.read_bytes()))
            if fault=='space':code=code.replace('need='+str(recovery.space_budget(files,spec['size'],len(engine)+len(rollback))['skip_bytes']), 'need=999999999999')
            if fault=='size':code=code.replace('stat -c %s '+mapped('/'+launcher)+')" = 3','stat -c %s '+mapped('/'+launcher)+')" = 4')
            runner=put(root/'update.sh',code.encode())
            if fault=='history':put(root/'contents/ZX300-KEEP/state',b'changed evidence')
            if fault=='interface':put(physical('/system/vendor/sony/lib/libBtMw.so'),b'changed interface')
            if fault=='retained':put(device/kept,b'changed retained asset')
            result=subprocess.run(['C:/Program Files/Git/bin/bash.exe','-x',str(runner)],capture_output=True,text=True,timeout=90)
            if fault.startswith('prior:'):
                self.assertEqual((root/'contents/MUSIC/keep.mp3').read_bytes(),b'my music')
                self.assertEqual(request.read_bytes(),evidence_rows['request.txt'].encode())
                archive=root/'data'/('zx300-remix-verified-'+'d'*16)
                if fault=='prior:ok':
                    self.assertEqual(result.returncode,0,result.stderr[-3400:])
                    self.assertEqual((archive/'pending').read_bytes(),evidence_rows['pending'].encode())
                    self.assertEqual((device/launcher).read_bytes(),b'new')
                    self.assertTrue((prior/'pending').read_bytes().startswith(b'RXP1\n'+b'a'*16))
                else:
                    self.assertNotEqual(result.returncode,0)
                    self.assertFalse(archive.exists());self.assertFalse(tx.exists())
                    self.assertEqual((device/launcher).read_bytes(),b'old')
                return
            if fault=='none' or fault.startswith('metadata:'):
                self.assertEqual(result.returncode,0,result.stderr[-7000:])
                self.assertEqual((device/launcher).read_bytes(),b'new')
                self.assertEqual((tx/'state').read_text().strip(),'committed')
                self.assertEqual((root/'data/zx300-remix-native/pending').stat().st_size,217)
                self.assertFalse((tx/'result.txt').exists(),'Recovery must never publish normal-boot success')
                self.assertFalse((tx/'payload.tar.gz').exists())
                self.assertFalse((tx/'backup/2').exists())
                self.assertEqual((device/kept).read_bytes(),b'kept')
                metadata=None
                if fault.startswith('metadata:'):
                    metadata=root/'data/zx300-remix-native'/fault.split(':',1)[1]
                    metadata.write_bytes(b'partial post-commit metadata')
                repeat=subprocess.run(['C:/Program Files/Git/bin/bash.exe',str(runner)],capture_output=True,text=True,timeout=90)
                self.assertEqual(repeat.returncode,10,repeat.stderr)
                self.assertEqual((device/launcher).read_bytes(),b'old')
                self.assertEqual((tx/'state').read_text().strip(),'rolled-back')
                self.assertIn('\nrolled-back\n',(tx/'result.txt').read_text())
                if metadata is not None:self.assertEqual(metadata.read_bytes(),b'partial post-commit metadata')
            elif fault=='interrupted':
                self.assertEqual(result.returncode,10,result.stderr[-7000:])
                self.assertEqual((tx/'state').read_text().strip(),'rolled-back')
                self.assertEqual((device/launcher).read_bytes(),b'old')
                self.assertIn('\nrolled-back\n',(tx/'result.txt').read_text())
            else:
                self.assertNotEqual(result.returncode,0)
                self.assertFalse(tx.exists())
                self.assertEqual((device/launcher).read_bytes(),b'old')
            self.assertTrue((root/'contents/ZX300-KEEP/state').exists())

    def test_complete_wrapper_and_recovery_reentry(self):self.run_case('none')
    def test_chained_upgrade_preserves_completed_predecessor(self):
        for variant in ('ok','ack','backup','pending'):
            with self.subTest(variant=variant):self.run_case('prior:'+variant)
    def test_complete_wrapper_rolls_back_interrupted_engine(self):self.run_case('interrupted')
    def test_partial_postcommit_metadata_does_not_block_original_recovery(self):
        for name in ('boot.sha256','backups.sha256','pending.part','pending'):
            with self.subTest(name=name):self.run_case('metadata:'+name)
    def test_history_and_interface_changes_stop_before_transaction(self):
        for fault in ('history','interface','retained','space','size'):
            with self.subTest(fault=fault):self.run_case(fault)

if __name__=='__main__':unittest.main()
