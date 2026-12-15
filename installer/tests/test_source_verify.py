"""Synthetic source receipts. No adb, firmware packages or player files."""
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'installer'), str(ROOT / 'tools')]
import portable_upgrade
from portable_contract import canonical, normal, RECOVERY, sha
import source_verify as sv

ID, OLD, COMMIT, CHALLENGE = 'b'*16, 'a'*16, 'c'*40, 'd'*64
BEFORE = '71eea3fa-3002-4048-bb11-9772496b6000'
AFTER = '71eea3fa-3002-4048-bb11-9772496b6001'
BOOT = b'boot'
TX = sv.BASE+'source-'+ID+'/'
PRIVATE = 'data/zx300-remix-native/'
STATE = 'data/zx300-remix-source-'+ID+'/'
RX = 'contents/RX'+OLD+'/'
SH = shutil.which('sh')
if not SH and Path('C:/Program Files/Git/bin/sh.exe').is_file():
    SH = 'C:/Program Files/Git/bin/sh.exe'


def checks(content):
    return ''.join(sha(content[p])+'  /'+p+'\n' for p in sorted(content) if p != sv.PATHS[-1]).encode()


class BootVerification(unittest.TestCase):
    def setUp(self):
        names = set(portable_upgrade.layout.REQUIRED+portable_upgrade.archive.RUNTIME_REQUIRED)
        self.old = {path: path.encode() for path in names.union(sv.PATHS)}
        self.old[sv.PATHS[-1]] = checks(self.old)
        files = {p: dict(mode=0o644, size=len(raw), sha256=sha(raw)) for p, raw in self.old.items()}
        profile = dict(id=OLD, device_sha256='1'*64, usb_serial_sha256='2'*64,
                       model_id='0x23000004', installed_receipt_sha256='3'*64, normal=normal(sha(BOOT)),
                       recovery=RECOVERY.copy(), history_schema=2, history_sha256='4'*64, system_bytes=838860800)
        self.backup = checks({RX+'boot-before.img': BOOT})
        prior = dict(id=OLD, nonce='5'*64, upg='6'*64, manifest='7'*64, policy='explicit-skip',
                     checks=sha(self.old[sv.PATHS[-1]]), backups=sha(self.backup))
        self.previous = dict(version='1.3.0', verified=True, profile=profile, prior=prior, files=files)
        pin = patch.object(portable_upgrade.contract, 'INVENTORY', sha(canonical(files)))
        pin.start()
        self.addCleanup(pin.stop)

    def generate(self, **changes):
        args = dict(ident=ID, commit=COMMIT, previous=self.previous, paths=list(sv.PATHS),
                    boot_before=BEFORE, challenge=CHALLENGE)
        return sv.generate(**dict(args, **changes))

    def test_host_delta_binds_all_bytes_and_unchanged_entries(self):
        import source_upgrade as upgrade
        meta=dict(id=ID,commit=COMMIT,challenge=CHALLENGE,boot=BEFORE)
        arm=bytearray(64)
        arm[:6]=b'\x7fELF\x01\x01'
        arm[18]=40
        arm[37]=4
        blob=bytes(arm)
        inputs=[blob,blob,b'ZX300NativeCloud.qml visibleArtRows',blob+b'ZRAM_BOOT RUST_LITE_PRESSURE']
        data,pending,rows=upgrade.payload(self.previous,meta,inputs)
        self.assertEqual(list(data),list(sv.PATHS))
        self.assertEqual(checks(dict(self.old,**data)),data[sv.PATHS[-1]])
        self.assertEqual(pending,('ZXS1\n'+ID+'\n'+COMMIT+'\n'+CHALLENGE+'\n'+sha(data[sv.PATHS[-1]])+'\n').encode())
        for i,r in enumerate(rows):
            self.assertEqual(r['before'],sha(self.old[sv.PATHS[i]]))
            self.assertEqual(r['after'],sha(data[sv.PATHS[i]]))
        for i in range(4):
            invalid=inputs.copy()
            invalid[i]=b'wrong'
            with self.assertRaises(ValueError):
                upgrade.payload(self.previous,meta,invalid)

    def test_preserve_adb_socket_only_and_stop_if_system_transaction_exists(self):
        import source_upgrade as upgrade
        from unittest.mock import Mock
        device=Mock()
        stage,state,tx=upgrade.paths(ID)
        upgrade.run_engine(device,stage,b'original')
        command=device.shell.call_args.args[0]
        self.assertIn(sha(b'original'), command)
        self.assertIn('socket:',command)
        self.assertIn('test ! -L /proc/self/fd/5',command)
        self.assertIn('5>&9 9>&-',command)
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            (work/'apply-requested').write_text('{"boot":"'+BEFORE+'"}')
            meta=dict(id=ID,boot=BEFORE,pending='e'*64)
            device.digest.return_value=meta['pending']
            device.shell.side_effect=ValueError('Already started')
            with patch.object(upgrade,'load_plan',return_value=(self.previous,meta)), \
                 patch.object(upgrade,'run_engine') as launch:
                with self.assertRaisesRegex(ValueError,'Already started'):
                    upgrade.resume_staged(device,work)
                self.assertIn('test ! -e '+tx, device.shell.call_args.args[0])
                launch.assert_not_called()

    def test_retained_history_requires_exact_evidence(self):
        import source_upgrade as upgrade
        _,state,_=upgrade.paths(ID)
        prefix=b'/data/original\ndirectory\n'
        link={'id':ID,'pending':sha(b'prior')}
        extra=(state+'\ndirectory\n'+link['pending']+'  '+state+'/pending\n').encode()
        raw=b''.join(sorted((prefix+extra).splitlines(keepends=True)))
        self.assertEqual(upgrade.retained_history(raw,sha(prefix),link),sha(raw))
        for bad in (prefix,raw+b'unknown\n',raw.replace(b'original',b'other'),
                    raw.replace(b'/pending',b'/extra'),raw+extra):
            with self.assertRaises(ValueError):
                upgrade.retained_history(bad,sha(prefix),link)

    def test_binds_original_receipts_and_files_without_rewriting_rx(self):
        before = deepcopy(self.previous)
        script = self.generate().decode('ascii')
        self.assertEqual(self.previous, before)
        self.assertNotIn('\r', script)
        for path, raw in self.records().items():
            if path.startswith((PRIVATE, RX)) and not path.endswith('boot-before.img'):
                self.assertIn(sha(raw), script, path)
        for i, path in enumerate(sv.PATHS):
            self.assertIn('check "$TX/backup/%d" %s' % (i, sha(self.old[path])), script)
        self.assertIn('ZXS-R1\\n'+ID+'\\n'+COMMIT+'\\n'+CHALLENGE, script)
        for term in ('setprop', 'RXR1', 'reboot', 'remount', 'normal-verify.log', 'result.txt" >'):
            self.assertNotIn(term, script)
        if SH:
            subprocess.run([SH, '-n'], input=script.encode(), check=True, timeout=10)

    def test_rejects_ambiguous_input(self):
        for changes in [dict(ident='F'*16), dict(ident=OLD), dict(challenge='5'*64),
                        dict(commit='a'*39), dict(challenge='1'*63+';'),
                        dict(boot_before=BEFORE+'\n'), dict(boot_before=None),
                        dict(boot_before='00000000-0000-0000-0000-000000000000'),
                        dict(paths=list(reversed(sv.PATHS))), dict(paths=sv.PATHS[:-1]),
                        dict(paths=['../bad']+list(sv.PATHS[1:])), dict(previous=None),
                        dict(previous=dict(self.previous, verified=False))]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.generate(**changes)

    def records(self):
        prior = self.previous['prior']
        def fields(*args):
            return ('\n'.join(args)+'\n').encode()
        result = fields('RXR1', OLD, prior['nonce'], 'verified', prior['manifest'])
        return {
            PRIVATE+'pending': fields('RXP1', OLD, prior['nonce'], prior['manifest'], prior['checks']),
            PRIVATE+'boot.sha256': fields(sha(BOOT)), PRIVATE+'backups.sha256': self.backup,
            RX+'request.txt': fields('RX1', OLD, prior['nonce'], prior['policy'], '2'*64, prior['upg']),
            RX+'result.txt': result, RX+'host-confirmed.txt': result, RX+'state': b'committed\n',
            RX+'system-backup-policy': fields(prior['policy']), RX+'boot-before.img': BOOT,
        }

    @unittest.skipUnless(SH, 'requires a POSIX shell')
    def test_receipt_once_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def put(path, data):
                target = root/path
                target.parent.mkdir(exist_ok=True, parents=True)
                target.write_bytes(data)
            def run(ok=True):
                proc = subprocess.run([SH, 'run.sh'], cwd=root, capture_output=True, timeout=20)
                self.assertEqual(proc.returncode == 0, ok, proc.stderr)
            (root/RX/'backup').mkdir(parents=True)
            for path, raw in self.records().items():
                put(path, raw)
            for i, path in enumerate(sv.PATHS):
                put(TX+'backup/'+str(i), self.old[path])
            put(TX+'state', b'committed\n')
            put('emmc@bootimg', BOOT)
            put('tmp/zx300-launcher.pid', b'1234\n')
            put('proc/cmdline', b'icx_pm_helper.icx_modelid=0x23000004\n')
            put('proc/mounts', b'/emmc@android /system ext4 ro,nodev 0 0\n/emmc@contents /contents vfat rw,nodev 0 0\n')
            boot = 'proc/sys/kernel/random/boot_id'
            put(boot, BEFORE.encode()+b'\n')
            script = self.generate()
            content = dict(self.old)
            for path in sv.PATHS[:4]:
                content[path] += b'updated'
            content[sv.PATHS[4]] = script
            for path, raw in content.items():
                put(path, raw)
            def install_table(data):
                put(sv.PATHS[-1], data)
                put(STATE+'pending', ('ZXS1\n%s\n%s\n%s\n%s\n' % (ID, COMMIT, CHALLENGE, sha(data))).encode())
            install_table(checks(content))
            # Redirect all device paths into this fixture. SHA checks remain real.
            body = script.decode().replace('B=/system/xbin/busybox', FIXTURE).replace('/bin/nvpflag', 'nvpflag')
            for prefix in ('/proc/', '/tmp/', '/emmc@bootimg', '=/system/', '=/data/', '=/contents/'):
                body = body.replace(prefix, prefix.replace('/', './', 1))
            body = body.replace('do regular "$path"', 'do regular ".$path"')
            put('run.sh', body.encode())
            result = root/STATE/'result'
            run(False)
            self.assertFalse(result.exists())
            put(boot, AFTER.encode()+b'\n')
            put(RX+'host-confirmed.txt', b'bad')
            run(False)
            put(RX+'host-confirmed.txt', self.records()[RX+'host-confirmed.txt'])
            install_table(checks({k:v for k,v in content.items() if k != sv.PATHS[4]}))
            run(False)
            self.assertFalse(result.exists())
            install_table(checks(content))
            run()
            expected = ('ZXS-R1\n%s\n%s\n%s\n%s\n%s\n' %
                        (ID, COMMIT, CHALLENGE, sha(checks(content)), AFTER)).encode()
            self.assertEqual(result.read_bytes(), expected)
            put(boot, AFTER[:-1].encode()+b'2\n')
            run()
            self.assertEqual(result.read_bytes(), expected)
            put(TX+'backup/3', b'bad')
            run(False)
            self.assertEqual(result.read_bytes(), expected)
            for path, raw in self.records().items():
                self.assertEqual((root/path).read_bytes(), raw)


FIXTURE = r'''B=bb
bb() {
    case "$1" in
        id) echo 0;;
        readlink) echo /system/vendor/rockbox-zx300/launcher;;
        pidof|sync) return 0;;
        sleep) return 1;;
        sha256sum)
            if test "$2" = -c; then sed 's|  /|  ./|' "$3" | sha256sum -c -
            else sha256sum "$2"; fi;;
        *) "$@";;
    esac
}
nvpflag() { if test "$2" = fup; then echo 0xFFFFFFFF; else echo 0x4C504D43; fi; }
'''


if __name__ == '__main__':
    unittest.main()
