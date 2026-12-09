import subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class QualityCache(unittest.TestCase):
 def test_cache_identity_and_replacement(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);dep=ROOT/'build/audio-test-deps'
   code=r'''#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include "cJSON.h"
#include "cache.h"
int main(void){
 assert(cache_owned_name("stream-123-456.mp3.quality",false));assert(!cache_owned_name("other.quality",false));
 assert(cache_owned_name("stream-123-456.mp3.ranges",false));assert(cache_owned_name("stream-123-456.mp3.request.next",false));
 assert(!cache_owned_name("account.ranges",false));assert(!cache_owned_name("stream-123-456.mp3.request.bad",false));
 int fd=open(NCACHE "/source",O_RDWR|O_CREAT|O_EXCL,0600);assert(fd>=0);assert(write(fd,"old-audio",9)==9);
 cJSON*song=cJSON_Parse("{\"id\":\"123\",\"name\":\"Fixture\"}");assert(cache_commit(fd,song,9));assert(cache_matches("123","default"));assert(!cache_matches("123","lossless"));
 cJSON*q=cJSON_Parse("{\"requested\":\"lossless\",\"level\":\"lossless\",\"format\":\"flac\"}");cJSON_AddItemToObject(song,"quality",q);
 assert(pwrite(fd,"new-audio",9,0)==9);assert(cache_commit(fd,song,9));assert(cache_matches("123","lossless"));assert(!cache_matches("123","default"));
 char file[512],bytes[10]={0};assert(cache_ready("123",file,sizeof(file)));int cached=cache_open(file);assert(read(cached,bytes,9)==9);assert(!strcmp(bytes,"new-audio"));close(cached);
 assert(!cache_matches("../123","lossless"));close(fd);cJSON_Delete(song);return 0;
}'''
   (p/'test.c').write_text(code)
   subprocess.run(['cc','-std=c11','-O1','-DNCACHE="'+td+'"','-I'+str(ROOT/'tools/native-cloud'),'-I'+str(dep),str(p/'test.c'),str(dep/'cJSON.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)
if __name__=='__main__':unittest.main()
