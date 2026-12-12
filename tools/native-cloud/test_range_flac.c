/* Actual dr_flac seek through production range-aware read callbacks. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "stream_ranges.h"
#ifdef _WIN32
#include <io.h>
static int test_pread(int fd,void*p,size_t n,long offset){long old=_lseek(fd,0,SEEK_CUR);if(_lseek(fd,offset,SEEK_SET)<0)return -1;int got=_read(fd,p,(unsigned)n);_lseek(fd,old,SEEK_SET);return got;}
#define pread test_pread
static uint64_t clock_ms(void){return GetTickCount64();}
#else
static uint64_t clock_ms(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
#endif
#define DR_FLAC_IMPLEMENTATION
#define DR_FLAC_NO_OGG
#include "vendor/dr_flac.h"
static unsigned metadata_reads;
static int available(const char*path,unsigned long*bytes,unsigned long*total){metadata_reads++;(void)path;*bytes=STREAM_BLOCK;extern size_t source_size;*total=(unsigned long)source_size;return 0;}
#include "flac_stream.h"
size_t source_size;
struct producer {FILE*file;const char*path;unsigned char*source;struct stream_ranges map;size_t copied;};
static int provide(void*opaque){
 struct producer*p=opaque;uint64_t offset=ranges_requested(p->path,source_size);
 if(offset<source_size&&!ranges_has(&p->map,offset)){
  size_t n=source_size-offset;if(n>STREAM_BLOCK)n=STREAM_BLOCK;
  assert(!fseek(p->file,(long)offset,SEEK_SET));assert(fwrite(p->source+offset,1,n,p->file)==n);assert(!fflush(p->file));
  ranges_mark(&p->map,offset,offset+n);assert(ranges_save(p->path,&p->map));p->copied+=n;
 }
 return 1;
}
static int interrupted(void*opaque){(void)opaque;return 0;}
int main(int argc,char**argv){
 assert(argc==4);FILE*original=fopen(argv[1],"rb");assert(original);fseek(original,0,SEEK_END);source_size=(size_t)ftell(original);rewind(original);
 assert(source_size>STREAM_BLOCK*8);unsigned char*data=malloc(source_size);assert(data&&fread(data,1,source_size,original)==source_size);fclose(original);
 FILE*out=fopen(argv[3],"w+b");assert(out);assert(fwrite(data,1,STREAM_BLOCK,out)==STREAM_BLOCK);assert(!fflush(out));
 struct producer p={.file=out,.path=argv[3],.source=data,.copied=STREAM_BLOCK};assert(ranges_init(&p.map,source_size));ranges_mark(&p.map,0,STREAM_BLOCK);assert(ranges_save(p.path,&p.map));
 struct flac_input input={.fd=fileno(out),.size=source_size,.path=p.path,.pump=provide,.context=&p};
 for(int i=0;i<16;i++){unsigned char buf[1024];assert(flac_read(&input,buf,sizeof(buf))==sizeof(buf));assert(!memcmp(buf,data+i*1024,sizeof(buf)));}
 assert(metadata_reads==1);input.pos=0;
 drflac*f=drflac_open(flac_read,flac_seek,flac_tell,&input,NULL);assert(f);
 uint64_t target=f->totalPCMFrameCount*9/10;assert(drflac_seek_to_pcm_frame(f,target));
 int32_t actual[1024],expected[1024];assert(drflac_read_pcm_frames_s32(f,512,actual)==512);
 FILE*reference=fopen(argv[2],"rb");assert(reference);assert(!fseek(reference,(long)(target*8),SEEK_SET));assert(fread(expected,8,512,reference)==512);assert(!memcmp(expected,actual,sizeof(actual)));
 assert(!input.failed&&p.copied<source_size*3/4);assert(ranges_end(&p.map,0)<source_size/2);
 size_t before=p.copied;assert(drflac_seek_to_pcm_frame(f,target));assert(drflac_read_pcm_frames_s32(f,512,actual)==512);assert(p.copied==before);
 assert(!memcmp(expected,actual,sizeof(actual)));drflac_close(f);fclose(reference);
 input.pump=interrupted;input.pos=source_size/2;assert(!flac_read(&input,actual,sizeof(actual)));assert(input.interrupted);
 fclose(out);free(data);puts("FLAC seek: exact target PCM, prefix skipped, blocks reused, cancellation passed");return 0;
}
