"""Exercise noisy contact ownership and the production cloud scroll integrator."""
import subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class PanTests(unittest.TestCase):
 def test_contact_and_motion(self):
  source=(ROOT/'sources/astrapod/apps-ipod/screens/cloud_music.c').read_text()
  body=source[source.index('static int list_pixels;'):source.index('static void previous_next(')]
  prefix=r'''
#include <assert.h>
#include <string.h>
#include "zx300-pan.h"
#define MAX(a,b) ((a)>(b)?(a):(b))
#define MIN(a,b) ((a)<(b)?(a):(b))
enum {SEARCH,PLAYER,LYRICS,ACCOUNT,NETWORK};
struct mp3entry {unsigned elapsed;};
static struct {long ms;} lyrics[100];
static int page,count=20,my_view,lyric_count,dev_count,dev_top,lyric_scroll,top;
static bool follow_lyrics;
static bool cloud_track(struct mp3entry *t){t->elapsed=0;return false;}
static struct zx300_pan_contact mailbox;
void zx300_touch_scroll_region(int a,int b){(void)a;(void)b;}
struct zx300_pan_contact zx300_touch_scroll_contact(void){return mailbox;}
'''
  main=r'''
int main(void){
 struct zx300_pan_filter p={0};
 zx300_pan_sample(&p,true,200,500,0,252,642);
 for(int i=1;i<10;i++)zx300_pan_sample(&p,true,200,500+(i%3)-1,i*10,252,642);
 assert(!p.contact.vertical && p.contact.dy==0);
 zx300_pan_sample(&p,true,201,480,100,252,642);assert(p.contact.vertical);
 unsigned id=p.contact.id;
 zx300_pan_sample(&p,false,201,480,110,252,642);
 zx300_pan_sample(&p,true,202,478,130,252,642);assert(p.contact.id==id && p.contact.down);
 zx300_pan_sample(&p,false,202,478,140,252,642);
 zx300_pan_sample(&p,false,202,478,180,252,642);assert(!p.contact.down);
 zx300_pan_sample(&p,true,200,200,200,252,642);
 zx300_pan_sample(&p,true,200,150,230,252,642);assert(!p.contact.vertical);
 zx300_pan_sample(&p,false,200,150,240,252,642);
 zx300_pan_sample(&p,false,200,150,280,252,642);
 zx300_pan_sample(&p,true,200,500,300,252,642);
 zx300_pan_sample(&p,true,240,502,330,252,642);
 zx300_pan_sample(&p,true,242,400,360,252,642);assert(!p.contact.vertical);
 /* Slow vertical motion stays monotonic; identical samples do not add rows. */
 page=SEARCH;scroll.key=-1;unsigned now=1000000;
 mailbox=(struct zx300_pan_contact){.id=10,.x=200,.y=500,.down=true};scroll_update(0,now);
 int old=list_pixels;
 for(int i=1;i<=150;i++){
  mailbox.vertical=true;mailbox.dy=-i;
  scroll_update(0,now+=16667);assert(list_pixels>=old);old=list_pixels;
 }
 assert(list_pixels>=148 && list_pixels<=150);
 for(int i=0;i<30;i++)scroll_update(0,now+=16667);
 assert(list_pixels==150);
 mailbox.down=false;scroll_update(0,now+=16667);assert(scroll.velocity==0);
 /* Fast release coasts, clamps, and settles without reversing. */
 mailbox=(struct zx300_pan_contact){.id=11,.down=true};scroll_update(0,now+=16667);
 for(int i=1;i<=20;i++){mailbox.vertical=true;mailbox.dy=-i*12;scroll_update(0,now+=16667);}
 mailbox.down=false;old=list_pixels;
 for(int i=0;i<100;i++){scroll_update(0,now+=16667);assert(list_pixels>=old);old=list_pixels;assert(list_pixels<=15*78);}
 assert(!scroll.active);
 /* A new touch stops inertia; a different page cannot inherit a fling. */
 scroll.velocity=500;mailbox=(struct zx300_pan_contact){.id=12,.y=500,.down=true};scroll_update(0,now+=16667);
 assert(scroll.velocity==0&&scroll.stop_tap);
 scroll.velocity=500;mailbox=(struct zx300_pan_contact){.id=13,.y=770,.down=true};scroll_update(0,now+=16667);
 assert(scroll.velocity==0&&!scroll.stop_tap);
 page=PLAYER;scroll_update(8,now+=16667);assert(list_pixels==0&&!scroll.active);
 return 0;
}
'''
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'test.c').write_text(prefix+body+main)
   subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(ROOT/'sources/astrapod/firmware/export'),str(p/'test.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)
if __name__=='__main__':unittest.main()
