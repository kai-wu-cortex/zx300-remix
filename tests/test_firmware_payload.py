"""Payload corruption and bounded device extraction contract tests."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import subprocess
import tarfile
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'installer')]
from first_install.layout import REQUIRED
from first_install.archive import RUNTIME_REQUIRED


def sha(data):
    return hashlib.sha256(data).hexdigest()


def bundle(path):
    names = sorted(set(REQUIRED + RUNTIME_REQUIRED))
    files = {n: ('fixture ' + n).encode() for n in names}
    manifest = {'schema': 2, 'kind': 'first-install-complete', 'runtime': {'files': {}},
                'files': {n: {'sha256': sha(b), 'size': len(b), 'mode': 493}
                          for n, b in files.items()}}
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('manifest.json', json.dumps(manifest))
        for n, b in files.items():
            z.writestr('payload/' + n, b)
    return files, manifest


class PayloadTests(unittest.TestCase):
    def setUp(self):
        source = ROOT/'tools/firmware_payload.py'
        self.assertTrue(source.exists(), 'Self-contained payload builder missing')
        spec = importlib.util.spec_from_file_location('firmware_payload', source)
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)

    def test_deterministic_archive_preserves_every_verified_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, manifest = bundle(root/'full.zip')
            a = self.m.make_archive(root/'full.zip', root/'a.tar.gz')
            b = self.m.make_archive(root/'full.zip', root/'b.tar.gz')
            self.assertEqual((root/'a.tar.gz').read_bytes(), (root/'b.tar.gz').read_bytes())
            self.assertEqual(a['sha256'], b['sha256'])
            with tarfile.open(root/'a.tar.gz') as tar:
                self.assertEqual(set(tar.getnames()), {'manifest.json'} | {'payload/'+n for n in files})
                self.assertEqual(json.load(tar.extractfile('manifest.json')), manifest)
                for n, data in files.items():
                    self.assertEqual(tar.extractfile('payload/'+n).read(), data)
                    self.assertEqual(tar.getmember('payload/'+n).mode, 493)
            with self.assertRaises(FileExistsError):
                self.m.make_archive(root/'full.zip', root/'a.tar.gz')

    def test_corrupt_or_extra_zip_member_rejected_before_output(self):
        for name in ['payload/system/vendor/sony/bin/evil', '../evil']:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                bundle(root/'full.zip')
                with zipfile.ZipFile(root/'full.zip', 'a') as z:
                    z.writestr(name, b'evil')
                with self.assertRaises(ValueError):
                    self.m.make_archive(root/'full.zip', root/'out.tar.gz')
                self.assertFalse((root/'out.tar.gz').exists())

    def test_chunk_hashes_include_padding_and_reassemble_exact_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'archive'
            data = b'x' * (8192 + 17)
            p.write_bytes(data)
            chunks, spec = self.m.split_archive(p, chunk_size=4096)
            self.assertEqual([len(c) for c in chunks], [4096, 4096, 17])
            self.assertEqual(b''.join(chunks), data)
            self.assertEqual(spec['size'], len(data))
            self.assertEqual(spec['sha256'], sha(data))
            for c, row in zip(chunks, spec['chunks']):
                self.assertEqual(row['sha256'], sha(c))
                self.assertEqual(row['padded_sha256'], sha(c.ljust(row['padded_size'], b'\0')))
            script = self.m.extract_script(spec, transaction='/contents/RX0123456789abcdef', first_index=12)
            self.assertIn('-12 ', script)
            self.assertIn('-14 ', script)
            self.assertIn(spec['sha256'], script)
            self.assertNotIn('/tmp/', script)
            self.assertNotIn('mount ', script)
            self.assertNotIn('nvpflag', script)

    def test_rejects_unbounded_inputs_and_tampered_specs(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'archive'; p.write_bytes(b'checked')
            for size in (0, 1, 4097, 16*1024*1024, True):
                with self.subTest(size=size), self.assertRaises(ValueError):
                    self.m.split_archive(p, chunk_size=size)
            _, spec = self.m.split_archive(p)
            for path in ('/tmp/test', '/contents/../system', '/contents/RXfoo;reboot'):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    self.m.extract_script(spec, transaction=path, first_index=2)
            for index in (0, 64, True):
                with self.subTest(index=index), self.assertRaises(ValueError):
                    self.m.extract_script(spec, transaction='/contents/RX0123456789abcdef', first_index=index)
            spec['chunks'][0]['size'] += 1
            with self.assertRaises(ValueError):
                self.m.extract_script(spec, transaction='/contents/RX0123456789abcdef', first_index=2)

    @unittest.skipUnless(Path('C:/Program Files/Git/bin/bash.exe').exists(), 'Git Bash required')
    def test_extraction_executes_and_refuses_corruption_reordering_and_replay(self):
        def unix(p):
            return '/' + p.as_posix()[0].lower() + p.as_posix()[2:]
        for failure in ('none', 'padding', 'truncate', 'reorder'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root/'archive').write_bytes(b'a'*4096 + b'b'*4096 + b'last')
                chunks, spec = self.m.split_archive(root/'archive', chunk_size=4096)
                tx = root/'tx'; tx.mkdir()
                for i, chunk in enumerate(chunks):
                    data = chunk.ljust(spec['chunks'][i]['padded_size'], b'\0')
                    if failure == 'padding' and i == 2:
                        data = data[:-1] + b'x'
                    if failure == 'truncate' and i == 0:
                        data = data[:-1]
                    if failure == 'reorder' and i < 2:
                        data = chunks[1-i]
                    (root/str(i+12)).write_bytes(data)
                (root/'UPG').write_bytes(b'UPG unchanged')
                (root/'bb').write_text('#!/bin/sh\nexec "$@"\n', newline='\n')
                (root/'fw').write_text('#!/bin/sh\ncp "'+unix(root)+'/${3#-}" "$4"\n', newline='\n')
                text = self.m.extract_script(spec, transaction='/contents/RX0123456789abcdef', first_index=12)
                text = text.replace('B=/xbin/busybox', 'B="'+unix(root/'bb')+'"')
                text = text.replace('/bin/fwpchk', '"'+unix(root/'fw')+'"')
                text = text.replace('/contents/RX0123456789abcdef', unix(tx))
                text = text.replace('/contents/NW_WM_FW.UPG', unix(root/'UPG'))
                path = root/'extract.sh'; path.write_text(text, newline='\n')
                run = lambda: subprocess.run(['C:/Program Files/Git/bin/bash.exe', path.as_posix()],
                                             capture_output=True, text=True, timeout=25)
                result = run()
                if failure == 'none':
                    self.assertEqual(result.returncode, 0, result.stderr)
                    expected = (root/'archive').read_bytes()
                    self.assertEqual((tx/'payload.tar.gz').read_bytes(), expected)
                    self.assertNotEqual(run().returncode, 0)
                    self.assertEqual((tx/'payload.tar.gz').read_bytes(), expected)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse((tx/'payload.tar.gz').exists())
                self.assertEqual((root/'UPG').read_bytes(), b'UPG unchanged')


if __name__ == '__main__':
    unittest.main()
