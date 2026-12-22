"""Exercise the production chunk publisher and download deadline with real IO."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class ChunkTests(unittest.TestCase):
 def test_chunks_and_continuous_download(self):
  source = (ROOT / 'tools/pan/cloud_music.c').read_text()
  callbacks = source[source.index('static char stream_path'):source.index('static int account_ready')]
  retry = source[source.index('static int fetch_audio'):source.index('static cJSON *json_get')]
  code = '''#define _DEFAULT_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>
typedef size_t mbedtls_md5_context;
static int mbedtls_md5_update(size_t *s,void*p,size_t n){(void)p;*s+=n;return 0;}
static int cancelled,stream_mode=1;
''' + callbacks + '''
static int fetch(const char*u,struct sink*s,long seconds){(void)u;(void)s;assert(seconds>60&&seconds<=1800);return 1;}
''' + retry + r'''
int main(int argc,char**argv){
 assert(argc==2);snprintf(stream_path,sizeof(stream_path),"%s/stream-audio",argv[1]);
 snprintf(stream_state,sizeof(stream_state),"%s.state",stream_path);stream_total=131080;
 FILE*f=fopen(stream_path,"w+b");assert(f);size_t hash=0;
 struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
 struct sink s={.max=stream_total,.file=f,.md5=&hash,.http_status=200,.published_ms=(uint64_t)t.tv_sec*1000+t.tv_nsec/1000000};
 char bytes[16384]={0};assert(publish_stream(0,0));
 assert(receive(bytes,1,sizeof(bytes),&s)==sizeof(bytes));assert(s.published==0);
 for(int i=0;i<3;i++)assert(receive(bytes,1,sizeof(bytes),&s)==sizeof(bytes));
 assert(s.published==65536&&stream_announced);
 /* Slow arrivals publish on the next callback after 250 ms, not per packet. */
 s.published_ms-=251;assert(receive(bytes,1,16,&s)==16);assert(s.published==65552);
 size_t before=s.published;assert(receive(bytes,1,16,&s)==16);assert(s.published==before);
 while(s.size<s.max){size_t n=s.max-s.size;if(n>sizeof(bytes))n=sizeof(bytes);assert(receive(bytes,1,n,&s)==n);}
 assert(s.published==s.max&&hash==s.size);
 FILE*state=fopen(stream_state,"r");assert(state);size_t got,total;int status;
 assert(fscanf(state,"%zu %zu %d",&got,&total,&status)==3);fclose(state);
 assert(got==s.max&&total==s.max&&status==0); /* Only final MD5 can publish 1. */
 assert(fseek(f,0,SEEK_END)==0&&ftell(f)==(long)s.max);fclose(f);
 stream_flac=1;assert(fetch_audio("fixture",&s));stream_flac=0;assert(fetch_audio("fixture",&s));
 return 0;
}
'''
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'test.c').write_text(code)
   subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-function','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test'),td],check=True,capture_output=True,text=True)

LYRIC_SOURCE = r'''
#include <assert.h>
#include "lrc_format.h"
int main(void){
 const char *input="[ar:歌手]\r\n[00:17.971]第一句\n[00:02.5][00:03]重复\n"
                   "[00:04:567]冒号\n[00:75.009]进位\n[0:0]正文[01:02.345]\n";
 const char *expected="[ar:歌手]\r\n[00:17.97]第一句\n[00:02.50][00:03.00]重复\n"
                      "[00:04.56]冒号\n[01:15.00]进位\n[00:00.00]正文[01:02.345]\n";
 char *out=zx_lrc_two_digit(input);
 assert(out&&!strcmp(out,expected));
 char *again=zx_lrc_two_digit(out);
 assert(again&&!strcmp(again,out)&&!zx_lrc_two_digit(NULL));
 free(again);free(out);
 const char *raw="[ti:Demo]\n[00:01.234]hello\r\n[0:02][0:03.5]again";
 const char *translated="[00:03.500][00:02.00] 重复  \r\n[00:01.234]你好\n"
                        "[00:01.234]冗余\n[00:01.235]不同步\n[00:02.00] \n";
 out=zx_lrc_bilingual(raw,translated);
 assert(out&&!strcmp(out,"[ti:Demo]\n[00:01.234]hello\r\n[00:01.234]〔译〕你好\n"
                         "[0:02][0:03.5]again\n[0:02]〔译〕重复\n[0:03.5]〔译〕重复\n"));
 free(out);
 assert(!zx_lrc_bilingual(raw,NULL)&&!zx_lrc_bilingual(raw,"[0:01.235]错位"));
 assert(!zx_lrc_bilingual(raw,"[0:01.234]  \r\n[ar:歌手]"));
 char large[ZX_LRC_MAX+1];memset(large,'a',ZX_LRC_MAX);
 memcpy(large,"[00:01.234]",11);large[ZX_LRC_MAX]=0;
 assert(!zx_lrc_bilingual(large,translated));
 return 0;
}
'''

class MediaTests(unittest.TestCase):
 def test_lyric_merge_and_export(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);src=p/'test.c';src.write_text(LYRIC_SOURCE,encoding='utf-8')
   subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-I',str(ROOT/'tools/native-cloud'),
                   str(src),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)

 def test_publish_with_art_and_sidecar(self):
  deps=ROOT/'build/audio-test-deps'
  if not (deps/'cJSON.c').is_file():deps=ROOT/'build/pan-r22/cjson-1.7.19'
  with tempfile.TemporaryDirectory() as td:
   exe=Path(td)/'test'
   subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-function',
                   '-fsanitize=address,undefined','-I'+str(deps),
                   str(ROOT/'tools/native-cloud/test_music_publish.c'),str(deps/'cJSON.c'),
                   '-o',str(exe)],check=True)
   subprocess.run([str(exe)],cwd=td,check=True)

if __name__=='__main__': unittest.main()
