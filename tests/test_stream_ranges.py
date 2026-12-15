"""Portable production range-map tests (CC may point to zig cc on Windows)."""
import os, shlex, subprocess, tempfile, unittest, struct, wave, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
class RangeTests(unittest.TestCase):
 def test_flac_wait_budget(self):
  with tempfile.TemporaryDirectory() as td:
   exe=Path(td)/('flac-wait.exe' if os.name=='nt' else 'flac-wait')
   subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c11','-O1','-UNDEBUG',str(ROOT/'tools/native-cloud/test_flac_wait.c'),'-o',str(exe)],check=True)
   subprocess.run([str(exe),str(Path(td)/'stream')],check=True,timeout=10)
 def test_cdn_range_callbacks(self):
  with tempfile.TemporaryDirectory() as td:
   exe=Path(td)/('range-cdn.exe' if os.name=='nt' else 'range-cdn')
   includes=['-I'+os.environ['CURL_INCLUDE']] if os.environ.get('CURL_INCLUDE') else []
   subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c11','-O1','-UNDEBUG']+includes+[str(ROOT/'tools/pan/test_range_download.c'),'-o',str(exe)],check=True)
   subprocess.run([str(exe),str(Path(td)/'stream')],check=True,timeout=10)
 def test_flac_seek_skips_missing_prefix(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);raw=bytearray();pcm=bytearray();seed=171
   for _ in range(96000*3*2):
    seed=(1664525*seed+1013904223)&0xffffffff
    v=(seed>>8)-8388608;pcm+=struct.pack('<i',v*256);raw+=int(v&0xffffff).to_bytes(3,'little')
   (p/'reference.pcm').write_bytes(pcm)
   with wave.open(str(p/'source.wav'),'wb') as w:w.setnchannels(2);w.setsampwidth(3);w.setframerate(96000);w.writeframes(raw)
   if shutil.which('flac'):subprocess.run(['flac','--silent','--force',str(p/'source.wav'),'-o',str(p/'source.flac')],check=True)
   else:
    import soundfile as sf
    data,rate=sf.read(p/'source.wav',dtype='int32');sf.write(p/'source.flac',data,rate,subtype='PCM_24')
   exe=p/('flac-seek.exe' if os.name=='nt' else 'flac-seek')
   subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c11','-O1','-UNDEBUG',str(ROOT/'tools/native-cloud/test_range_flac.c'),'-lm','-o',str(exe)],check=True)
   subprocess.run([str(exe),str(p/'source.flac'),str(p/'reference.pcm'),str(p/'stream')],check=True,timeout=25)
   player=p/('flac-play.exe' if os.name=='nt' else 'flac-play')
   subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c11','-O1','-UNDEBUG',str(ROOT/'tools/native-cloud/test_flac_player.c'),'-lm','-o',str(player)],check=True)
   subprocess.run([str(player),str(p/'source.flac'),str(p/'reference.pcm'),str(p/'play')],check=True,timeout=15)
   # Keep audio and STREAMINFO intact. Exercise a small and a much larger
   # optional index, including a padding block before the last header.
   src=(p/'source.flac').read_bytes()
   end=4
   while True:
    last=src[end]&128;end+=4+int.from_bytes(src[end+1:end+4],'big')
    if last:break
   head=src[:4]+b'\0'+src[5:42]+b'\x01\0\0\x05'+bytes(5)
   for points in (16,4096,4097,250000):
    # First frame at byte offset zero, followed by legal placeholder slots.
    table=bytes(16)+src[10:12]+(b'\xff'*8+bytes(10))*(points-1)
    (p/'indexed.flac').write_bytes(head+b'\x83'+len(table).to_bytes(3,'big')+table+src[end:])
    subprocess.run([str(player),str(p/'indexed.flac'),str(p/'reference.pcm'),str(p/'indexed'),'96000',str(points)],check=True,timeout=15)
   for rate,channels in ((8000,1),(44100,2)):
    raw16=b''.join(struct.pack('<h',i%65536-32768) for i in range(rate*channels))
    (p/'ref16.pcm').write_bytes(b''.join(struct.pack('<i',(i%65536-32768)*65536)*(2//channels) for i in range(rate*channels)))
    with wave.open(str(p/'src16.wav'),'wb') as w:w.setnchannels(channels);w.setsampwidth(2);w.setframerate(rate);w.writeframes(raw16)
    if shutil.which('flac'):subprocess.run(['flac','--silent','--force',str(p/'src16.wav'),'-o',str(p/'src16.flac')],check=True)
    else:
     data,sr=sf.read(p/'src16.wav',dtype='int32');sf.write(p/'src16.flac',data,sr,subtype='PCM_16')
    subprocess.run([str(player),str(p/'src16.flac'),str(p/'ref16.pcm'),str(p/'play16'),str(rate),'0'],check=True,timeout=15)
 def test_mp3_seek(self):
  with tempfile.TemporaryDirectory() as td:
   exe=Path(td)/('seek.exe' if os.name=='nt' else 'seek')
   subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c11','-O1','-UNDEBUG',str(ROOT/'tools/native-cloud/test_mp3_seek.c'),'-lm','-o',str(exe)],check=True)
   subprocess.run([str(exe)],check=True,timeout=10)
 def test_ranges(self):
  with tempfile.TemporaryDirectory() as td:
   exe=Path(td)/('ranges.exe' if os.name=='nt' else 'ranges')
   subprocess.run(shlex.split(os.environ.get('CC','cc'))+['-std=c11','-D_DEFAULT_SOURCE','-O1','-UNDEBUG','-Wall','-Wextra','-Wno-unused-function',str(ROOT/'tools/native-cloud/test_stream_ranges.c'),'-o',str(exe)],check=True)
   subprocess.run([str(exe),str(Path(td)/'audio')],check=True,timeout=10)
if __name__=='__main__':unittest.main()
