"""Nano launcher input boundaries and untrusted video container validation."""
from pathlib import Path
import subprocess,tempfile,unittest,importlib.util,struct,wave
ROOT=Path(__file__).resolve().parents[1]
class NanoTests(unittest.TestCase):
 def test_hit_regions_and_video_bounds(self):
  source=r'''
#include <assert.h>
#include <string.h>
#include "nano_home.h"
#include "nano_video_format.h"
int main(void){
 for(int row=0;row<3;row++)for(int col=0;col<2;col++)
  assert(nano_home_hit(128+col*224,150+row*222)==row*2+col);
 assert(nano_home_hit(240,150)==-1);assert(nano_home_hit(128,40)==-1);
 assert(nano_home_hit(-1,120)==-1);assert(nano_home_hit(480,120)==-1);
 assert(nano_home_hit(352,773)==-1);
 assert(nano_home_page_hit(176,773)==0);assert(nano_home_page_hit(240,773)==1);
 assert(nano_home_page_hit(304,773)==2);assert(nano_home_page_hit(336,773)==-1);
 assert(nano_home_page_hit(240,743)==-1);assert(nano_home_page_hit(143,773)==-1);
 for(int y=0;y<800;y++)for(int x=0;x<480;x++)
  if(nano_home_page_hit(x,y)>=0)assert(nano_home_hit(x,y)==-1);
 unsigned char h[32]={'Z','X','V','1',0xe0,1,0,0,0x0e,1,0,0,24,0,0,0,24,0,0,0,0x44,0xac};
 struct nano_video_info v;uint64_t length=32+480*270*2*24;
 assert(nano_video_parse(h,length,&v)&&v.width==480&&v.height==270);
 assert(!nano_video_parse(h,length-1,&v));assert(!nano_video_parse(h,length+1,&v));
 h[12]=0;assert(!nano_video_parse(h,length,&v));h[12]=31;assert(!nano_video_parse(h,length,&v));h[12]=24;
 h[4]=0xff;assert(!nano_video_parse(h,length,&v));h[4]=0xe0;
 memset(h+16,255,4);assert(!nano_video_parse(h,UINT64_MAX,&v));
 h[0]=0;assert(!nano_video_parse(h,length,&v));return 0;}
'''
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'p.c').write_text(source)
   subprocess.run(['cc','-std=c99','-fsanitize=address,undefined','-I',str(ROOT/'sources/astrapod/apps-ipod/screens'),str(p/'p.c'),'-o',str(p/'p')],check=True)
   subprocess.run([str(p/'p')],check=True)
 def test_conversion_timestamps_silent_audio_and_no_overwrite(self):
  spec=importlib.util.spec_from_file_location('converter',ROOT/'tools/convert_nano_video.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);src=p/'source.mp4';out=p/'clip.zxv'
   subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','testsrc2=size=160x90:rate=24','-t','0.5','-c:v','mpeg4',str(src)],check=True)
   result=mod.convert(src,out)
   h=struct.unpack('<4s7I',out.read_bytes()[:32]);self.assertEqual(h,(b'ZXV1',480,270,24,12,44100,0,0))
   self.assertEqual(out.stat().st_size,32+480*270*2*12)
   with wave.open(str(out.with_suffix('.wav'))) as w:
    self.assertEqual(w.getnchannels(),2);self.assertEqual(w.getframerate(),44100);self.assertEqual(w.getnframes(),22050)
    self.assertEqual(set(w.readframes(22050)),{0})
   before=out.read_bytes()
   with self.assertRaises(FileExistsError):mod.convert(src,out)
   self.assertEqual(out.read_bytes(),before)
if __name__=='__main__':unittest.main()
