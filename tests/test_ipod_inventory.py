"""Nano 7 has an eleventh MSE entry; never silently omit encrypted OSOS."""
import json,struct,subprocess,sys,tempfile,unittest
from pathlib import Path
class InventoryTests(unittest.TestCase):
 def test_nano7_eleventh_entry_and_400_byte_header(self):
  b=bytearray(0x20000);b[0x100:0x104]=b']ih[';struct.pack_into('<I',b,0x104,0x4000)
  for i in range(11):
   name=b'soso' if i==10 else (b'crsr' if i==9 else f'{i:04d}'.encode())
   offset=0x6000+i*0x1000
   struct.pack_into('<4s4s8I',b,0x5000+i*40,b'DNAN',name,0,offset,0x404,0,0,0,0,0)
   b[offset:offset+8]=b'87402.0'+bytes([4 if i==9 else 3])
   struct.pack_into('<I',b,offset+12,4);b[offset+0x400:offset+0x404]=b'test'
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);(root/'fw').write_bytes(b)
   subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'tools/inspect_ipod_ui.py'),str(root/'fw'),str(root/'report')],check=True,capture_output=True)
   r=json.loads((root/'report').read_text());self.assertEqual(len(r['images']),11)
   self.assertEqual(r['images'][-1]['name'],'osos');self.assertTrue(r['images'][-1]['encrypted'])
   self.assertFalse(r['images'][9]['encrypted']);self.assertFalse(r['decryption_performed'])
if __name__=='__main__':unittest.main()
