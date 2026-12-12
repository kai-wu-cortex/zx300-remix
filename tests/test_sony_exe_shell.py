"""Bounded Sony SFX repacking; updater execution is never part of these tests."""
import importlib.util
from pathlib import Path
import struct
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))

class SonyShell(unittest.TestCase):
    def setUp(self):
        p=ROOT/'tools/sony_exe_shell.py'
        self.assertTrue(p.exists(),'Official SFX codec missing')
        spec=importlib.util.spec_from_file_location('sony_exe_shell',p)
        self.m=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.m)

    def fixture(self):
        prefix=bytearray(475136);prefix[:2]=b'MZ';struct.pack_into('<I',prefix,60,128)
        prefix[128:132]=b'PE\0\0';struct.pack_into('<H',prefix,152,0x10b)
        cab=bytearray(36);cab[:4]=b'MSCF';struct.pack_into('<I',cab,8,len(cab))
        marker='!!!53AAED7C-68E7-413C-A5FD-D9F76477D66A'.encode('utf-16le')
        table=bytes(28)+struct.pack('<II',len(marker)//2,2)+marker
        entries=[('Settings.ini',b'fixture settings'),('E8FF0748-2339-49f9-9A79-824D7561736C.cab',bytes(cab))]
        for name,data in entries:table+=struct.pack('<II',len(name),len(data))+name.encode('utf-16le')+bytes(8)
        return bytes(prefix)+table+entries[0][1]+bytes(x^255 for x in cab)

    def test_roundtrip_preserves_stub_and_cab(self):
        raw=self.fixture();p=self.m.parse(raw)
        rebuilt=self.m.repack(raw,b'changed settings',p['cab'])
        out=self.m.parse(rebuilt)
        self.assertEqual(out['settings'],b'changed settings')
        self.assertEqual(out['cab'],p['cab'])
        # Only checksum and certificate-directory fields may change in the PE.
        before=bytearray(raw[:475136]);after=bytearray(rebuilt[:475136])
        for start,n in [(216,4),(280,8)]:before[start:start+n]=after[start:start+n]
        self.assertEqual(before,after)

    def test_rejects_path_traversal_and_trailing_payload(self):
        raw=self.fixture()
        for changed in (raw+b'junk',raw.replace('Settings.ini'.encode('utf-16le'),'../evil-.ini'.encode('utf-16le'))):
            with self.assertRaises(ValueError):self.m.parse(changed)

    def test_rejects_modified_or_unbounded_cab(self):
        raw=self.fixture();p=self.m.parse(raw)
        for cab in (b'bad',p['cab']+b'junk'):
            with self.assertRaises(ValueError):self.m.repack(raw,p['settings'],cab)

    def test_drops_old_authenticode_instead_of_claiming_original_signature(self):
        raw=bytearray(self.fixture());pad=(-len(raw))%8;raw+=bytes(pad)
        offset=len(raw);certificate=struct.pack('<IHH',8,0x200,2)
        struct.pack_into('<II',raw,280,offset,len(certificate));raw+=certificate
        out=self.m.repack(bytes(raw),b'new',self.m.parse(bytes(raw))['cab'])
        self.assertEqual(struct.unpack_from('<II',out,280),(0,0))
        self.assertEqual(self.m.parse(out)['certificate_bytes'],0)

if __name__=='__main__':unittest.main()
