"""Non-CPU-boost hosted input waits must consume the precise frame deadline."""
from pathlib import Path
import subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class FrameWaitTests(unittest.TestCase):
 def test_nonboost_wait_dispatch(self):
  text=(ROOT/'sources/astrapod/firmware/drivers/button_queue.c').read_text()
  body=text.split('#else /* ndef HAVE_ADJUSTABLE_CPU_FREQ */',1)[1].split('#endif /* HAVE_ADJUSTABLE_CPU_FREQ */',1)[0]
  harness='''
#include <assert.h>
struct queue_event {int id;};
static int waits,timeout;
static int button_frame_wait(struct queue_event *ev,int ticks){waits++;timeout=ticks;ev->id=42;return 1;}
BODY
int main(void){struct queue_event ev={0};button_queue_wait(&ev,1);assert(waits==1 && timeout==1 && ev.id==42);button_queue_wait(&ev,0);assert(waits==2 && timeout==0);button_queue_wait(&ev,-1);assert(waits==3 && timeout==-1);return 0;}
'''.replace('BODY',body)
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'test.c').write_text(harness)
   subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)
