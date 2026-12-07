"""Exercise the production cover reader/downloader against both catalog schemas."""
import subprocess, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Artwork(unittest.TestCase):
 def test_metadata_cache_and_download(self):
  code=(ROOT/'tools/pan/cloud_music.c').read_text()
  production=code[code.index('static int cover_bytes('):code.index('static int cache_song(')]
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)
   prefix=r'''
#include <curl/curl.h>
#include "cJSON.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
struct sink {char *data;size_t size,max;};
static int details,downloads,fail,format;
static const char *str(cJSON *j,const char *key){cJSON*v=cJSON_GetObjectItemCaseSensitive(j,key);return cJSON_IsString(v)?v->valuestring:NULL;}
static cJSON *json_get(const char *u){assert(strstr(u,"/api/song/detail/"));details++;return cJSON_Parse("{\"songs\":[{\"album\":{\"picUrl\":\"http://p1.music.126.net/fallback.jpg\"}}]}");}
static int fetch(const char*u,struct sink*s,long seconds){(void)seconds;downloads++;assert(strstr(u,"https://p1.music.126.net/"));assert(strstr(u,"param=480y480"));if(fail)return 0;
 static const unsigned char jpeg[]={255,216,255,217};
 static const unsigned char png[]={137,80,78,71,13,10,26,10,0,0,0,0,0,0,0,0,'I','E','N','D',0,0,0,0};
 s->size=format?sizeof(png):sizeof(jpeg);s->data=malloc(s->size);memcpy(s->data,format?png:jpeg,s->size);return 1;}
static void meta(const char*id,const char*text){char path[1024];snprintf(path,sizeof(path),CACHE "/%s.json",id);FILE*f=fopen(path,"w");assert(f);fputs(text,f);fclose(f);}
'''
   main=r'''
int main(void){
 meta("1","{\"al\":{\"picUrl\":\"http://p1.music.126.net/new.jpg\"}}");assert(artwork("1"));assert(downloads==1&&details==0);
 assert(artwork("1"));assert(downloads==1);
 meta("2","{\"album\":{\"picUrl\":\"http://p1.music.126.net/old.jpg\"}}");assert(artwork("2"));assert(downloads==2&&details==0);
 assert(artwork("3"));assert(details==1); // Missing metadata still resolves.
 FILE*f=fopen(CACHE "/4.jpg","w");fputs("broken",f);fclose(f);assert(artwork("4"));assert(details==2);
 fail=1;assert(!artwork("5"));assert(access(CACHE "/5.jpg",F_OK));fail=0;assert(artwork("5"));
 format=1;assert(artwork("6"));int before=downloads;assert(artwork("6"));assert(downloads==before);
 meta("7","{\"al\":{\"picUrl\":\"http://p1.music.126.net.evil.test/image\"}}");assert(!artwork("7"));assert(downloads==before);
 assert(!symlink(CACHE "/1.jpg",CACHE "/8.jpg.new"));assert(!artwork("8"));assert(artwork("1"));
 return 0;
}
'''
   src=p/'test.c';src.write_text(prefix+production+main)
   subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-fsanitize=address,undefined','-D_DARWIN_C_SOURCE','-DCACHE="'+td+'"','-I'+str(ROOT/'build/pan-r22/cjson-1.7.19'),str(src),str(ROOT/'build/pan-r22/cjson-1.7.19/cJSON.c'),'-lcurl','-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True,capture_output=True)
if __name__=='__main__':unittest.main()
