"""Execute the production retained-texture endpoint branch in both directions."""
import subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class SceneEndpoint(unittest.TestCase):
 def test_retained_pages_and_dirty_fallback(self):
  src=(ROOT/'sources/astrapod/apps-ipod/ui/scene.c').read_text()
  begin=src.index('        if (!shown && scene->gpu_slide_ready')
  branch=src[begin:src.index('\n#endif',begin)]
  pre=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#define LCD_WIDTH 480
#define PAGE_PIXELS 4
typedef uint16_t fb_data;
struct ui_scene { int handle,backdrop_handle,pan_top; bool gpu_slide_ready,rows_changed,target_front; struct {int from,to;} tween; };
static fb_data pages[12],backdrop[4];
static int pins,calls,edge_seen; static bool chrome_seen;
static const fb_data *left_seen,*right_seen;
static fb_data *core_get_data_pinned(int h){pins++;return h==2?backdrop:pages;}
static void core_put_data_pinned(void *p){(void)p;pins--;}
static fb_data *surface(fb_data *p,bool front){return p+(front?PAGE_PIXELS:0);}
static bool zx300_gpu_slide(const fb_data *l,const fb_data *r,int e,int t,bool c,bool refresh){
 assert(!refresh&&t==0);calls++;edge_seen=e;chrome_seen=c;left_seen=l;right_seen=r;return true;
}
static bool endpoint(struct ui_scene *scene,bool target_changed){bool shown=false;
'''
  post=r'''
return shown;}
int main(void){
 struct ui_scene s={.handle=1,.gpu_slide_ready=true,.target_front=true,.tween={480,0}};
 assert(endpoint(&s,false));assert(edge_seen==0&&chrome_seen&&left_seen==pages&&right_seen==pages+4&&pins==0);
 s.tween.from=-480;
 assert(endpoint(&s,false));assert(edge_seen==480&&!chrome_seen&&left_seen==pages+4&&right_seen==pages&&pins==0);
 /* Modal pop reuses its separate backdrop and the target chrome. */
 s.backdrop_handle=2;s.target_front=false;s.tween.from=0;s.tween.to=480;
 assert(endpoint(&s,false));assert(edge_seen==480&&!chrome_seen&&left_seen==backdrop&&right_seen==pages&&pins==0);
 int before=calls;
 assert(!endpoint(&s,true));assert(calls==before);
 s.rows_changed=true;assert(!endpoint(&s,false));assert(calls==before);
 s.rows_changed=false;s.gpu_slide_ready=false;assert(!endpoint(&s,false));assert(calls==before);
 return 0;
}
'''
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'test.c').write_text(pre+branch+post)
   subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)
if __name__=='__main__':unittest.main()
