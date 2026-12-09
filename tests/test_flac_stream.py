import math,struct,subprocess,tempfile,unittest,wave
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class ProgressiveFlac(unittest.TestCase):
 def test_progressive_decoder(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);pcm=bytearray();raw=bytearray();seed=171
   for i in range(96000*2):
    seed=(1664525*seed+1013904223)&0xffffffff
    v=(seed>>8)-8388608;pcm+=struct.pack('<i',v*256);raw+=int(v&0xffffff).to_bytes(3,'little')
   (p/'reference.pcm').write_bytes(pcm)
   with wave.open(str(p/'source.wav'),'wb') as w:w.setnchannels(2);w.setsampwidth(3);w.setframerate(96000);w.writeframes(raw)
   subprocess.run(['flac','--silent','--force',str(p/'source.wav'),'-o',str(p/'source.flac')],check=True)
   subprocess.run(['cc','-std=c11','-O1','-fsanitize=address,undefined',str(ROOT/'tools/native-cloud/test_flac_stream.c'),'-lm','-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test'),str(p/'source.flac'),str(p/'reference.pcm'),str(p/'stream.flac')],check=True,timeout=20)
if __name__=='__main__':unittest.main()
