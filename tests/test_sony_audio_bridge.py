"""Offline transport and firmware signature checks, not hardware emulation."""
import importlib.util
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('contract', ROOT/'tools/verify_sony_audio_contract.py')
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)

class ContractTests(unittest.TestCase):
    def test_original_signatures_and_mutation(self):
        catalog = json.loads((ROOT/'evidence/pcm-routing/sony-qt-audio.json').read_text())
        source = (ROOT/'bridge/sony-audio/sony_audio_adapter.cpp').read_text()
        count, errors = contract.verify(catalog, source)
        self.assertEqual(count, 15)
        self.assertEqual(errors, [])
        _, errors = contract.verify(catalog, source.replace('"OnDacStartDialogAccepted"', '"GuessUsbStart"'))
        self.assertEqual(len(errors), 1)

@unittest.skipUnless(shutil.which('cc'), 'requires host compiler')
class TransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='sony-audio-', dir='/tmp')
        cls.binary = Path(cls.temp.name)/'client'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-DSONY_AUDIO_CLIENT_MAIN',
                        str(ROOT/'bridge/sony-audio/sony_audio_client.c'), '-o', str(cls.binary)], check=True)
    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()
    def exchange(self, parts=(), stall=False):
        path = str(Path(self.temp.name)/'socket')
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(path); server.listen(1)
        observed = []
        def serve():
            conn, _ = server.accept()
            with conn:
                received = b''
                while not received.endswith(b'\n'):
                    piece = conn.recv(1024)
                    if not piece: break
                    received += piece
                observed.append(received)
                if stall: time.sleep(1.35)
                for part in parts:
                    try: conn.sendall(part)
                    except (BrokenPipeError, ConnectionResetError): break
                    time.sleep(0.01)
        worker = threading.Thread(target=serve); worker.start()
        result = subprocess.run([str(self.binary), path, '{"protocol":1,"command":"status"}'],
                                capture_output=True, text=True, timeout=3)
        worker.join(2); server.close(); Path(path).unlink()
        self.assertEqual(observed, [b'{"protocol":1,"command":"status"}\n'])
        return result
    def test_fragmented_reply(self):
        result = self.exchange([b'{"result":', b'"ok"}\n'])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {'result': 'ok'})
    def test_truncated_response(self):
        self.assertNotEqual(self.exchange([b'{"result":"ok"}']).returncode, 0)
    def test_peer_disconnect(self):
        self.assertNotEqual(self.exchange().returncode, 0)
    def test_deadline(self):
        result = self.exchange(stall=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('timed out', result.stderr.lower())
    def test_oversized_response(self):
        self.assertNotEqual(self.exchange([b'x'*32768+b'\n']).returncode, 0)
    def test_embedded_nul(self):
        self.assertNotEqual(self.exchange([b'{}\x00\n']).returncode, 0)
    def test_absent_service(self):
        result = subprocess.run([str(self.binary), str(Path(self.temp.name)/'absent'), '{}'],
                                capture_output=True, timeout=2)
        self.assertNotEqual(result.returncode, 0)
