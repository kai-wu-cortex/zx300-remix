"""Run production progressive-publish and buffer-window code under sanitizers."""
import subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class StreamTests(unittest.TestCase):
 def test_publication_waits_for_audio_after_id3(self):
  source=(ROOT/'tools/pan/cloud_music.c').read_text()
  publish=source[source.index('static char stream_path'):source.index('struct sink')]
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)
   code='''#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <assert.h>
'''+publish+r'''
int main(int argc,char **argv){
 (void)argc;snprintf(stream_path,sizeof(stream_path),"%s/stream-123-99.mp3",argv[1]);
 snprintf(stream_state,sizeof(stream_state),"%s.state",stream_path);stream_total=200000;
 FILE *f=fopen(stream_path,"wb");assert(f);
 unsigned char h[10]={'I','D','3',3,0,0,0,0,8,0}; /* 1024 byte tag */
 assert(fwrite(h,1,10,f)==10);assert(!fflush(f));
 assert(publish_stream(0,0));assert(!stream_announced);
 assert(publish_stream(65536,0));assert(!stream_announced);
 assert(stream_ready_at==65536+1034);
 assert(publish_stream(66570,0));assert(stream_announced);
 char line[80];FILE *state=fopen(stream_state,"r");assert(state);assert(fgets(line,sizeof(line),state));fclose(state);
 assert(!strcmp(line,"66570 200000 0\n"));
 assert(publish_stream(200000,1));assert(publish_stream(0,-1));
 stream_announced=0;stream_flac=1;
 assert(publish_stream(66570,0));assert(!stream_announced);
 assert(publish_stream(200000,0));assert(!stream_announced);
 assert(publish_stream(0,-1));assert(!stream_announced);
 assert(publish_stream(200000,1));assert(stream_announced);
 fclose(f);return 0;
}
'''
   (p/'test.c').write_text(code)
   subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
   out=subprocess.run([str(p/'test'),td],capture_output=True,text=True,check=True)
   self.assertEqual(out.stdout.count('/CloudMusic/stream-123-99.mp3'),2)
 def test_buffer_never_reads_unpublished_bytes(self):
  source=(ROOT/'sources/astrapod/apps-ipod/audio/buffering.c').read_text()
  start=source.index('        if (!strncmp(h->path, "/CloudMusic/stream-"')
  end=source.index('\n#endif',start)
  guard=source[start:end].replace('return true;','return 0;')
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);guard=guard.replace('/CloudMusic/stream-',td+'/stream-').replace(', 19)',', '+str(len(td+'/stream-'))+')')
   code='''#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <unistd.h>
#include <string.h>
#include <assert.h>
#include <fcntl.h>
#include <sys/stat.h>
#define MAX_PATH 1024
#define MIN(a,b) ((a)<(b)?(a):(b))
struct handle {char path[256];int fd;off_t end,filesize;};
static off_t ffilesize(int fd){struct stat st;assert(!fstat(fd,&st));return st.st_size;}
static int window(struct handle *h,int requested){ssize_t copy_n=requested;while(1){
'''+guard+'''
return copy_n;}return -1;}
int main(int argc,char **argv){(void)argc;struct handle h={.end=60000,.filesize=200000};
snprintf(h.path,sizeof(h.path),"%s/stream-123.mp3",argv[1]);h.fd=open(h.path,O_RDWR|O_CREAT,0600);assert(h.fd>=0);assert(!ftruncate(h.fd,200000));
char path[300];snprintf(path,sizeof(path),"%s.state",h.path);FILE *f=fopen(path,"w");assert(f);fputs("65536 200000 0\\n",f);fclose(f);
assert(window(&h,32768)==5536);h.end=65536;assert(window(&h,32768)==0);assert(h.filesize==200000);
h.end=150000;assert(window(&h,32768)==0); /* seek ahead must wait, not read holes */
f=fopen(path,"w");fputs("200000 200000 1\\n",f);fclose(f);assert(window(&h,32768)==32768);
f=fopen(path,"w");fputs("0 200000 -1\\n",f);fclose(f);assert(window(&h,32768)==-1);assert(h.filesize==h.end);
close(h.fd);return 0;}
'''
   (p/'test.c').write_text(code)
   subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test'),td],check=True)
if __name__=='__main__':unittest.main()
