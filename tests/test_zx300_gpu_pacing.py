"""Exercise the real pacing implementation with an EGL swap clock."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class GpuPacingTests(unittest.TestCase):
    def test_swap_progress_and_no_swap_wait(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);src=ROOT/'sources/astrapod/apps-ipod/ui'
            for name in ('pace.c','pace.h','animation.h'):shutil.copy(src/name,p/name)
            (p/'config.h').write_text('#define SONY_NWZX300 1\n#define HAVE_BUTTON_FRAME_DEADLINE 1\n')
            (p/'system.h').write_text('''#include <stdint.h>
extern uint32_t test_clock;
#define USEC_TIMER test_clock
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
''')
            (p/'kernel.h').write_text('#define HZ 100\n#define TIMEOUT_NOBLOCK 0\nvoid yield(void);\nvoid sleep(int);\n')
            (p/'button.h').write_text('#include <stdint.h>\nvoid button_arm_frame_deadline(uint32_t);\nvoid button_sleep_frame(int);\n')
            (p/'hwscroll.h').write_text('#include <stdbool.h>\n#include <stdint.h>\nbool ui_hwscroll_latest(uint32_t *);\n')
            (p/'lcd-vsync.h').write_text('')
            (p/'zx300-gpu.h').write_text('#include <stdint.h>\nuint32_t zx300_gpu_present_serial(void);\n')
            (p/'test.c').write_text(r'''
#include "config.h"
#include "pace.h"
#include "animation.h"
#include <assert.h>
uint32_t test_clock, serial;
uint32_t zx300_gpu_present_serial(void){return serial;}
bool ui_hwscroll_latest(uint32_t *v){(void)v;return false;}
void button_arm_frame_deadline(uint32_t v){(void)v;}
void button_sleep_frame(int v){(void)v;}
void sleep(int v){(void)v;}
void yield(void){}
unsigned ui_clock_frame(uint32_t elapsed){return ((uint64_t)elapsed<<8)/ui_frame_period_q8();}
uint32_t ui_frame_clock(unsigned frame){return ((uint64_t)frame*ui_frame_period_q8())>>8;}
int main(void){
 struct ui_pace p={0}; uint32_t start=100000;
 /* A queued swap can return in 1 ms; never produce an unbounded burst. */
 uint32_t deadline=start;
 for(unsigned i=0;i<40;i++){
  test_clock=deadline+1000;serial++;
  uint32_t next=ui_pace_next(&p,start);
  assert((int32_t)(next-test_clock)>0);
  assert(next-deadline>=16660 && next-deadline<=16670);
  deadline=next;
  assert(ui_pace_frame(&p)==ui_clock_frame(deadline-start)+1);
 }
 /* A texture reuse stall must not add a second full-frame sleep. */
 test_clock=deadline+30000;serial++;
 assert(ui_pace_next(&p,start)==test_clock);deadline=test_clock;
 test_clock=deadline+1000;serial++;
 assert(ui_pace_next(&p,start)==deadline+16667);
 /* Held frames still receive a timer deadline; no busy loop. */
 test_clock+=200;
 assert((int32_t)(ui_pace_next(&p,start)-test_clock)>0);
 start=0xffff0000u;test_clock=start+500000;serial++;
 assert((int32_t)(ui_pace_next(&p,start)-test_clock)>0);
 assert(ui_pace_frame(&p)>=30);
 serial=0;test_clock+=1000;
 assert((int32_t)(ui_pace_next(&p,start)-test_clock)>0);
 return 0;
}
''')
            subprocess.run(['cc','-std=c99','-fsanitize=address,undefined','-I',str(p),str(p/'pace.c'),str(p/'test.c'),'-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)
if __name__=='__main__':unittest.main()
