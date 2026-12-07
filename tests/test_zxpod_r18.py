"""Exercise actual persistence and raw queue gesture code under ASan/UBSan."""
from pathlib import Path
import subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'sources/astrapod'
class ZxpodR18Tests(unittest.TestCase):
 def test_drag_ownership_and_release_debounce(self):
  body=r'''
#include <assert.h>
#include "zx300-touch.h"
int main(void){
 struct zx300_drag_state s={0};intptr_t p;
 assert(!zx300_drag_sample(&s,true,true,200,300,0));
 assert(!zx300_drag_sample(&s,true,true,430,300,5)); /* cannot steal a scroll */
 assert(!zx300_drag_sample(&s,true,false,430,300,10));
 p=zx300_drag_sample(&s,true,true,430,300,20);
 assert(zx300_touch_is_drag(p)&&!zx300_touch_is_tap(p)&&!zx300_touch_is_swipe(p));
 assert(zx300_drag_phase(p)==ZX300_DRAG_BEGIN);
 assert(!zx300_drag_sample(&s,true,true,431,301,25));
 p=zx300_drag_sample(&s,true,true,430,500,30);
 assert(zx300_drag_phase(p)==ZX300_DRAG_MOVE && zx300_touch_y(p)==500);
 assert(!zx300_drag_sample(&s,true,false,430,500,35));
 assert(!zx300_drag_sample(&s,true,true,430,501,50)); /* noisy release */
 assert(s.owned);
 assert(!zx300_drag_sample(&s,true,false,430,501,60));
 p=zx300_drag_sample(&s,true,false,430,501,100);
 assert(zx300_drag_phase(p)==ZX300_DRAG_END && !s.owned);
 assert(!zx300_drag_sample(&s,true,false,430,501,110)); /* one commit */
 zx300_drag_sample(&s,true,true,430,500,120);
 assert(!zx300_drag_sample(&s,false,true,430,500,130)&&!s.owned);
 assert(!zx300_drag_sample(&s,true,true,430,500,140)); /* no held-finger reentry */
 return 0;
}'''
  self.compile(body,[SRC/'firmware/export'])
 def compile(self,body,includes):
  with tempfile.TemporaryDirectory() as td:
   d=Path(td);(d/'p.c').write_text(body)
   subprocess.run(['cc','-std=c99','-fsanitize=address,undefined',*[a for i in includes for a in ('-I',str(i))],str(d/'p.c'),'-o',str(d/'p')],check=True)
   subprocess.run([str(d/'p')],check=True)
 def test_read_only_playlist_paths(self):
  self.compile(r'''
#include <assert.h>
#include "viewer_path.h"
int main(void){
 const char *literal="/.rockbox/library/user/zxpod-favorites.m3u8";
 char copy[128];const char *dir,*file;
 assert(playlist_viewer_split_path(literal,copy,sizeof(copy),&dir,&file));
 assert(!strcmp(dir,"/.rockbox/library/user")&&!strcmp(file,"zxpod-favorites.m3u8"));
 assert(!strcmp(literal,"/.rockbox/library/user/zxpod-favorites.m3u8"));
 assert(playlist_viewer_split_path("/收藏.m3u8",copy,sizeof(copy),&dir,&file));
 assert(!strcmp(dir,"/")&&!strcmp(file,"收藏.m3u8"));
 assert(playlist_viewer_split_path("list.m3u8",copy,sizeof(copy),&dir,&file));
 assert(!strcmp(file,"list.m3u8"));
 assert(!playlist_viewer_split_path("/directory/",copy,sizeof(copy),&dir,&file));
 assert(!playlist_viewer_split_path(literal,copy,8,&dir,&file));
 assert(!playlist_viewer_split_path("",copy,sizeof(copy),&dir,&file));return 0;
}''',[SRC/'apps-ipod/playlist'])
 def test_atomic_favorites(self):
  source=(SRC/'apps-ipod/ui/zxpod_favorites.c').read_text()
  source='\n'.join(x for x in source.splitlines() if not x.startswith('#include "'))
  with tempfile.TemporaryDirectory() as td:
   d=Path(td)
   body=r'''
#include <assert.h>
#include <stdbool.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#define MAX_PATH 1024
#define ROCKBOX_DIR "."
#define ZXPOD_FAVORITES_PATH "favorites.m3u8"
static int app_mkdir(const char *s){return mkdir(s,0700);}
#define mkdir app_mkdir
'''+source+r'''
int main(void){
 assert(zxpod_favorite_toggle("/Music/夜航.flac"));
 assert(zxpod_favorite_contains("/Music/夜航.flac"));
 assert(zxpod_favorite_toggle("/Music/second.flac"));
 assert(zxpod_favorite_toggle("/Music/夜航.flac"));
 assert(!zxpod_favorite_contains("/Music/夜航.flac"));
 assert(zxpod_favorite_contains("/Music/second.flac"));
 assert(!zxpod_favorite_toggle("bad\npath"));
 assert(zxpod_favorites_generation()==3);
 /* Oversized old record must survive unchanged; no partial rewrite. */
 int fd=open(ZXPOD_FAVORITES_PATH,O_WRONLY|O_TRUNC);assert(fd>=0);
 for(int i=0;i<1100;i++)assert(write(fd,"x",1)==1);close(fd);
 assert(!zxpod_favorite_toggle("/Music/third.flac"));
 struct stat st;assert(!stat(ZXPOD_FAVORITES_PATH,&st)&&st.st_size==1100);
 assert(access(ZXPOD_FAVORITES_PATH ".tmp",F_OK)<0);
 return 0;
}'''
   (d/'p.c').write_text(body)
   subprocess.run(['cc','-fsanitize=address,undefined',str(d/'p.c'),'-o',str(d/'p')],check=True)
   subprocess.run([str(d/'p')],cwd=d,check=True)
if __name__=='__main__':unittest.main()
