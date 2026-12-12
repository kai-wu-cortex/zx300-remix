"""Compile and exercise the port's route parsing and amplifier selection."""
import os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Output(unittest.TestCase):
 def test_driver_has_checked_route_selection(self):
  source=Path(os.environ.get('ZX300_ASTRAPOD_SOURCE',str(ROOT/'sources/astrapod')))
  codec=(source/'firmware/target/hosted/sonynwz/nwzlinux-codec.c').read_text(encoding='utf-8')
  self.assertIn('zx300_read_output',codec,'ZX300 initialization still fixes the output to 3.5 mm')
  self.assertIn('zx300_output_amp(output)',codec)
  self.assertIn('alsa_controls_find_enum("headphone amp", amp)',codec)
  menu=(source/'apps-ipod/screens/sony_features.c').read_text(encoding='utf-8')
  self.assertIn('output_screen()',menu)
  self.assertIn('4.4 mm',menu)
 def test_route_contract(self):
  header=ROOT/'resources/astrapod/zx300_output_route.h'
  self.assertTrue(header.exists(), 'AstraPod has no validated balanced-output route')
  code=r'''
#include <assert.h>
#include <string.h>
#include "zx300_output_route.h"
int main(void){
 int mode=99;
 assert(zx300_output_parse("wired\n",6,&mode)&&mode==ZX300_OUTPUT_WIRED);
 assert(!strcmp(zx300_output_amp(mode),"smaster-se"));
 assert(zx300_output_parse("balanced\n",9,&mode)&&mode==ZX300_OUTPUT_BALANCED);
 assert(!strcmp(zx300_output_amp(mode),"smaster-btl"));
 assert(zx300_output_parse("balanced",8,&mode));
 const char *bad[]={"", "auto", "balanced junk", "balanced\nmaster gain=120", "balanced\r\n"};
 for(unsigned i=0;i<sizeof(bad)/sizeof(bad[0]);i++){
  mode=99;assert(!zx300_output_parse(bad[i],strlen(bad[i]),&mode));assert(mode==99);
 }
 char hidden[]={ 'w','i','r','e','d',0,'x' };
 assert(!zx300_output_parse(hidden,sizeof(hidden),&mode));
 assert(zx300_output_amp(-1)==0&&zx300_output_amp(99)==0);
 return 0;
}
'''
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder);(p/'test.c').write_text(code)
   cc=os.environ.get('ZX300_TEST_CC','cc');args=[cc]
   if Path(cc).name.lower()=='zig.exe':args.append('cc')
   exe=p/('test.exe' if os.name=='nt' else 'test')
   subprocess.run(args+['-std=c11','-Wall','-Wextra','-Werror','-I'+str(header.parent),str(p/'test.c'),'-o',str(exe)],check=True)
   subprocess.run([str(exe)],check=True)
if __name__=='__main__':unittest.main()
