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
#include <fcntl.h>
#include <sys/wait.h>
#include <sys/stat.h>
#define DR_FLAC_IMPLEMENTATION
#define DR_FLAC_NO_OGG
#include "vendor/dr_flac.h"
static uint64_t clock_ms(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
static int available(const char*path,unsigned long*bytes,unsigned long*total){char p[1024];snprintf(p,sizeof(p),"%s.state",path);FILE*f=fopen(p,"r");assert(f);int status=-1;assert(fscanf(f,"%lu %lu %d",bytes,total,&status)==3);fclose(f);return status;}
#include "flac_stream.h"
static void publish(const char*path,size_t n,size_t total,int state){char next[1024],final[1024];snprintf(next,sizeof(next),"%s.state.next",path);snprintf(final,sizeof(final),"%s.state",path);FILE*f=fopen(next,"w");assert(f);fprintf(f,"%zu %zu %d\n",n,total,state);assert(!fclose(f));assert(!rename(next,final));}
static int cancel(void*context){return clock_ms()<*(uint64_t*)context;}
int main(int argc,char**argv){
 assert(argc==4);int original=open(argv[1],O_RDONLY);assert(original>=0);struct stat st;assert(!fstat(original,&st)&&st.st_size>131072);size_t size=st.st_size;
 char*source=malloc(size);assert(source&&read(original,source,size)==(ssize_t)size);close(original);
 int fd=open(argv[3],O_RDWR|O_CREAT|O_EXCL,0600);assert(fd>=0);assert(pwrite(fd,source,65536,0)==65536);publish(argv[3],65536,size,0);
 pid_t child=fork();assert(child>=0);if(!child){usleep(250000);for(size_t at=65536;at<size;){size_t n=size-at;if(n>16384)n=16384;assert(pwrite(fd,source+at,n,at)==(ssize_t)n);at+=n;publish(argv[3],at,size,0);usleep(10000);}usleep(150000);publish(argv[3],size,size,1);_exit(0);}
 struct flac_input input={.fd=fd,.size=size,.path=argv[3]};drflac*f=drflac_open(flac_read,flac_seek,flac_tell,&input,NULL);assert(f&&f->sampleRate==96000&&f->bitsPerSample==24);
 FILE*pcm=fopen(argv[2],"rb");assert(pcm);int32_t decoded[1024],expected[1024];uint64_t count=0;bool progressive=false;
 for(;;){unsigned n=drflac_read_pcm_frames_s32(f,512,decoded);if(!n)break;if(!count){unsigned long got,total;progressive=available(argv[3],&got,&total)==0&&got<total;assert(progressive);}assert(fread(expected,8,n,pcm)==n);assert(!memcmp(decoded,expected,n*8));count+=n;}
 assert(progressive&&count==96000&&!input.failed);assert(flac_wait(&input,size,true));int status;assert(waitpid(child,&status,0)==child&&WIFEXITED(status)&&!WEXITSTATUS(status));drflac_close(f);fclose(pcm);
 /* Unwritten sparse bytes must block, then cancellation must be prompt. */
 publish(argv[3],0,size,0);uint64_t deadline=clock_ms()+60;input=(struct flac_input){.fd=fd,.size=size,.path=argv[3],.pump=cancel,.context=&deadline};assert(!flac_read(&input,decoded,64));assert(input.interrupted&&!input.failed&&clock_ms()<deadline+100);
 /* A one-read refill is insufficient: wait for the configured disk lead. */
 publish(argv[3],0,size,0);child=fork();assert(child>=0);
 if(!child){usleep(30000);publish(argv[3],64,size,0);usleep(90000);publish(argv[3],65600,size,0);_exit(0);}
 uint64_t started=clock_ms();input=(struct flac_input){.fd=fd,.size=size,.path=argv[3],.refill=65536};
 assert(flac_read(&input,decoded,64)==64);assert(clock_ms()-started>=100);assert(!input.failed&&!input.buffering);
 assert(waitpid(child,&status,0)==child&&WIFEXITED(status)&&!WEXITSTATUS(status));
 /* A final checksum failure is never accepted as a complete cached stream. */
 publish(argv[3],size,size,-1);input=(struct flac_input){.fd=fd,.size=size,.path=argv[3]};assert(!flac_wait(&input,size,true)&&input.failed);assert(!flac_read(&input,decoded,64));
 close(fd);free(source);puts("FLAC progressive exact PCM, sparse wait, cancellation and late failure passed");return 0;
}
