import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'installer/native/device-verify.sh'


class NativeReceipt(unittest.TestCase):
    def test_normal_boot_verification_checks_payload_and_does_not_accept_recovery_boot(self):
        self.assertTrue(SOURCE.exists(), 'Normal-boot verifier is missing')
        for fault in ('none', 'same-boot', 'payload', 'pending', 'foreign-result',
                      'boot', 'missing-boot-proof', 'backup', 'writable-system',
                      'partial-result', 'complete-result-part', 'committed-result', 'acked-result',
                      'empty-ack','partial-ack'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory(prefix='rx-receipt-') as tmp:
                root = Path(tmp)
                posix='/'+root.as_posix()[0].lower()+root.as_posix()[2:]
                ident='a'*16; nonce='b'*64; manifest='c'*64
                tx=root/'contents'/('RX'+ident);tx.mkdir(parents=True)
                data=root/'data/zx300-remix-native';data.mkdir(parents=True)
                base=root/'system/vendor/rockbox-zx300';base.mkdir(parents=True)
                (root/'proc/sys/kernel/random').mkdir(parents=True)
                (root/'proc/sys/kernel/random/boot_id').write_text('normal-boot\n')
                (root/'proc/mounts').write_text('/emmc@android /system ext4 '+('rw' if fault=='writable-system' else 'ro')+',relatime 0 0\n')
                (root/'emmc@bootimg').write_bytes(b'boot' if fault!='boot' else b'wrong')
                if fault!='missing-boot-proof':
                    (data/'boot.sha256').write_text(hashlib.sha256(b'boot').hexdigest()+'\n',newline='\n')
                (tx/'backup').mkdir()
                (tx/'backup/0').write_bytes(b'original' if fault!='backup' else b'bad')
                (data/'backups.sha256').write_text(hashlib.sha256(b'original').hexdigest()+'  '+posix+'/contents/RX'+ident+'/backup/0\n',newline='\n')
                (tx/'recovery-boot-id').write_text('normal-boot\n' if fault=='same-boot' else 'recovery-boot\n')
                payload=root/'checked';payload.write_bytes(b'known')
                checks=(hashlib.sha256(b'known').hexdigest()+'  '+posix+'/checked\n').encode()
                (base/'firmware-checksums.sha256').write_bytes(checks)
                digest=hashlib.sha256(checks).hexdigest()
                pending='RXP1\n'+ident+'\n'+nonce+'\n'+manifest+'\n'+digest+'\n'
                (data/'pending').write_text(pending if fault!='pending' else pending+'extra\n',newline='\n')
                (tx/'state').write_text('committed\n')
                expected='RXR1\n'+ident+'\n'+nonce+'\nverified\n'+manifest+'\n'
                if fault in ('partial-result','complete-result-part'):
                    (tx/'result.part').write_bytes(b'partial' if fault=='partial-result' else expected.encode())
                if fault in ('committed-result','acked-result'):(tx/'result.txt').write_bytes(expected.encode())
                if fault=='acked-result':(tx/'host-confirmed.txt').write_bytes(expected.encode())
                if fault in ('empty-ack','partial-ack'):(tx/'host-confirmed.txt').write_bytes(b'' if fault=='empty-ack' else b'partial')
                if fault=='payload': payload.write_bytes(b'bad')
                if fault=='foreign-result': (tx/'result.txt').write_text('foreign evidence\n')
                (root/'bb').write_text('#!/bin/sh\ncase "$1" in pidof) echo 123;exit 0;; sleep|sync) exit 0;; esac\nexec "$@"\n',newline='\n')
                (root/'nvpflag').write_text('#!/bin/sh\ncase "$2" in fup) echo 0xFFFFFFFF;; *) echo 0x4C504D43;; esac\n',newline='\n')
                code=SOURCE.read_text().replace('B=/system/xbin/busybox','B="'+posix+'/bb"')
                for prefix in ('/system/vendor','/data/','/contents/','/proc/','/emmc@'):
                    code=code.replace(prefix,posix+prefix)
                code=code.replace('/bin/nvpflag','"'+posix+'/nvpflag"')
                code=code.replace('/bin/setprop sys.sony.config msc','echo export >> "'+posix+'/usb-calls"')
                (root/'run.sh').write_text(code,newline='\n')
                result=subprocess.run(['C:/Program Files/Git/bin/bash.exe',str(root/'run.sh')],capture_output=True,text=True,timeout=30)
                if fault in ('none','partial-result','complete-result-part','committed-result','acked-result','empty-ack','partial-ack'):
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertEqual((tx/'result.txt').read_text(),'RXR1\n'+ident+'\n'+nonce+'\nverified\n'+manifest+'\n')
                    self.assertEqual((root/'usb-calls').exists(),fault!='acked-result')
                    if fault in ('empty-ack','partial-ack'):self.assertEqual((tx/'host-confirmed.txt').read_bytes(),b'' if fault=='empty-ack' else b'partial')
                    if fault in ('partial-result','complete-result-part'):
                        self.assertEqual((tx/'result.interrupted.0').read_bytes(),b'partial' if fault=='partial-result' else expected.encode())
                else:
                    self.assertNotEqual(result.returncode,0)
                    if fault=='foreign-result': self.assertEqual((tx/'result.txt').read_text(),'foreign evidence\n')
                    else: self.assertFalse((tx/'result.txt').exists())


if __name__=='__main__': unittest.main()
