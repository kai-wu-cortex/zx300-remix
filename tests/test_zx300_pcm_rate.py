"""Exercise production ALSA configuration rate mapping and failed retry state."""
from pathlib import Path
import subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class Rate(unittest.TestCase):
 def test_sink_mapping_and_retry(self):
  s=(ROOT/'sources/astrapod/firmware/target/hosted/pcm-alsa.c').read_text()
  fn=s[s.index('static void sink_set_freq_nolock('):s.index('static void sink_set_freq(uint16_t')]
  code=r'''
#include <assert.h>
#include <stdint.h>
#define logf(...) ((void)0)
static unsigned long rates[]={44100};
static struct {struct {unsigned long *samprs;} caps;} builtin_pcm_sink={{rates}};
static unsigned last_sample_rate,observed;
static int handle,calls,fail_hw,fail_sw;
static void snd_pcm_drop(int h){(void)h;}
static int set_hwparams(int h,unsigned rate){(void)h;calls++;observed=rate;return fail_hw?-1:0;}
static int set_swparams(int h){(void)h;return fail_sw?-1:0;}
'''+fn+r'''
int main(void){fail_hw=1;sink_set_freq_nolock(0);assert(observed==44100&&last_sample_rate==0&&calls==1);
fail_hw=0;sink_set_freq_nolock(0);assert(last_sample_rate==44100&&calls==2);
sink_set_freq_nolock(0);assert(calls==2);
last_sample_rate=0;fail_sw=1;sink_set_freq_nolock(0);assert(last_sample_rate==0);
fail_sw=0;sink_set_freq_nolock(0);assert(last_sample_rate==44100&&calls==4);return 0;}
'''
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'test.c').write_text(code)
   subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)
if __name__=='__main__':unittest.main()
