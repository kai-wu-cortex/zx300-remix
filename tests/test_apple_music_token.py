"""Use ephemeral keys and shadow devices only. No network or USB is needed."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from tools import apple_music_token as signer
except ModuleNotFoundError as exc:
    if exc.name != "cryptography":
        raise
    signer = None


@unittest.skipIf(signer is None, "install cryptography for Apple Music signing tests")
class SigningTests(unittest.TestCase):
    def setUp(self):
        self.key = signer.ec.generate_private_key(signer.ec.SECP256R1())
        self.kid = "KEY1234567"
        self.team = "ABC1234567"

    def keyfile(self, path):
        path.write_bytes(self.key.private_bytes(
            signer.serialization.Encoding.PEM, signer.serialization.PrivateFormat.PKCS8,
            signer.serialization.NoEncryption()))

    def test_load_named_p8(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/("Apple Music AuthKey_"+self.kid+".p8")
            self.keyfile(path)
            key, kid = signer.load_key(path)
            self.assertEqual(kid, self.kid)
            self.assertEqual(key.public_key().public_numbers(), self.key.public_key().public_numbers())
            with self.assertRaises(signer.SetupError):
                signer.load_key(path, self.team)
            self.key = signer.ec.generate_private_key(signer.ec.SECP384R1())
            self.keyfile(path)
            with self.assertRaises(signer.SetupError):
                signer.load_key(path)

    def test_signature_and_expiration(self):
        token = signer.make_token(self.key, self.kid, self.team, 600, 1000)
        h, c, s = (base64.urlsafe_b64decode(part+b"===") for part in token.split(b"."))
        self.assertEqual(json.loads(h), {"alg": "ES256", "kid": self.kid})
        self.assertEqual(json.loads(c), {"iss": self.team, "iat": 1000, "exp": 1600})
        self.assertEqual(len(s), 64)
        sig = signer.utils.encode_dss_signature(int.from_bytes(s[:32],"big"),int.from_bytes(s[32:],"big"))
        self.key.public_key().verify(sig,token.rsplit(b".",1)[0],signer.ec.ECDSA(signer.hashes.SHA256()))
        for lifetime in (30, 15777001):
            with self.assertRaises(signer.SetupError):
                signer.make_token(self.key,self.kid,self.team,lifetime,1000)
        with self.assertRaises(signer.SetupError):
            signer.make_token(self.key,self.kid,"invalid",600,1000)

    @patch("tools.apple_music_token.http.client.HTTPSConnection")
    def test_reject_redirect_or_invalid_token(self, http):
        reply = http.return_value.getresponse.return_value
        for status in (302,401,403,429):
            reply.status = status
            with self.assertRaises(signer.SetupError):
                signer.check_catalog(b"sample", "cn")
        self.assertEqual(http.call_count,4)
        for attempt in http.call_args_list:
            self.assertEqual(attempt.args,("api.music.apple.com",))
        reply.read.assert_not_called()

    @patch("tools.apple_music_token.http.client.HTTPSConnection")
    def test_verify_before_provision(self, http):
        reply = http.return_value.getresponse.return_value
        reply.status = 200
        reply.read.side_effect = [b'{"results":{"songs":[{"data":[{"type":"songs"}]}]}}',
                                  b'{"results":{"songs":{"data":[{"type":"songs"}]}}}']
        self.assertEqual(signer.check_catalog(b"sample","cn"),[1,1])
        self.assertEqual(http.return_value.close.call_count,2)

    def test_check_only_has_no_side_effects(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/("AuthKey_"+self.kid+".p8")
            self.keyfile(path)
            with patch.object(signer.sys,"argv",["setup","--key",str(path),"--check-key"]), \
                    patch.object(signer,"check_catalog") as remote, \
                    patch.object(signer,"verified_device") as device, \
                    patch.object(signer.sys,"stdout",new_callable=io.StringIO) as out:
                self.assertEqual(signer.main(),0)
                self.assertNotIn(self.kid,out.getvalue())
                remote.assert_not_called()
                device.assert_not_called()

    def test_only_provision_temporary_token(self):
        class Device:
            def __init__(self):
                self.commands = []
            def shell(self, cmd):
                self.commands.append(cmd)
            def push(self, local, remote):
                self.local = local
                self.data = local.read_bytes()
                self.remote = remote
            def digest(self, path):
                self.path = path
                return hashlib.sha256(self.data).hexdigest()
        device = Device()
        signer.provision(device, b"example.developer.token")
        self.assertEqual(device.data,b"example.developer.token")
        self.assertFalse(device.local.exists())
        self.assertTrue(device.remote.startswith(signer.TOKEN_DIR+"/.new-"))
        self.assertEqual(device.path,signer.TOKEN_DIR+"/developer-token")
        self.assertIn("chmod 600", device.commands[-1])
        self.assertNotIn("example.developer.token", "".join(device.commands))
