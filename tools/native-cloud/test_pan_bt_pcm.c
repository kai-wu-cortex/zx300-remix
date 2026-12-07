/* SPDX-License-Identifier: MIT */
#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <signal.h>
#include <unistd.h>
#include <poll.h>
#include <time.h>
#include <sys/wait.h>
#define MINIMP3_MAX_SAMPLES_PER_FRAME 2304
static volatile sig_atomic_t stopping;
static uint64_t clock_ms(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
#include "sony_bt_pcm.h"
static char socket_path[100];
#define PAN_PCM_SOCKET socket_path
#include "pan_bt_pcm.h"
static void run(bool valid){
 int listener=socket(AF_UNIX,SOCK_STREAM,0);assert(listener>=0);
 struct sockaddr_un address={.sun_family=AF_UNIX};strcpy(address.sun_path,socket_path);
 assert(!bind(listener,(void*)&address,sizeof(address)));assert(!listen(listener,1));
 pid_t child=fork();assert(child>=0);
 if(!child){
  int fd=accept(listener,NULL,NULL);assert(fd>=0);unsigned char header[12];
  assert(recv(fd,header,sizeof(header),MSG_WAITALL)==12);
  const unsigned char expected[12]={'Z','P','C','M',0x80,0xbb,0,0,2,0,0,0};assert(!memcmp(header,expected,12));
  unsigned char ack[8]={'Z','A','C','K',0x80,0xbb,0,0};if(!valid)ack[0]='X';
  assert(write(fd,ack,3)==3);usleep(1000);assert(write(fd,ack+3,5)==5);
  int16_t data[198];size_t bytes=0;ssize_t n;
  while(bytes<sizeof(data)&&(n=read(fd,(unsigned char*)data+bytes,sizeof(data)-bytes))>0)bytes+=(size_t)n;
  if(valid){assert(bytes==sizeof(data));for(unsigned i=0;i<99;i++)assert(data[i*2]==(int16_t)i&&data[i*2+1]==(int16_t)i);}
  else assert(bytes==0);
  close(fd);close(listener);_exit(0);
 }
 if(valid){
  assert(!pan_bt_open());assert(bt_send_timeout_ms==5000);int16_t mono[100];for(int i=0;i<100;i++)mono[i]=i;
  assert(pan_bt_write(mono,100,1,48000,120)==100);
  assert(pan_bt_write(mono,100,3,48000,120)<0);
 }else assert(pan_bt_open()<0&&bt_fd==-1);
 bt_close();int status;assert(waitpid(child,&status,0)==child&&WIFEXITED(status)&&WEXITSTATUS(status)==0);
 close(listener);unlink(socket_path);
}
static void stereo_channels(void){
 int pair[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,pair));bt_fd=pair[0];memset(&pan_resampler,0,sizeof(pan_resampler));bt_due=0;
 int16_t in[200],out[198];for(int i=0;i<100;i++){in[2*i]=1000+i;in[2*i+1]=-2000-i;}
 assert(pan_bt_write(in,100,2,48000,120)==100);assert(recv(pair[1],out,sizeof(out),MSG_WAITALL)==sizeof(out));
 for(int i=0;i<99;i++){assert(out[2*i]==in[2*i]);assert(out[2*i+1]==in[2*i+1]);}
 bt_close();close(pair[1]);
}
static void backpressure(void){
 int pair[2],size=4096;assert(!socketpair(AF_UNIX,SOCK_STREAM,0,pair));
 assert(!setsockopt(pair[0],SOL_SOCKET,SO_SNDBUF,&size,sizeof(size)));
 pid_t child=fork();assert(child>=0);
 if(!child){close(pair[0]);usleep(650000);unsigned char b[4096];size_t total=0;ssize_t n;
  while((n=read(pair[1],b,sizeof(b)))>0){for(ssize_t i=0;i<n;i++)assert(b[i]==0x5a);total+=(size_t)n;}
  assert(total==65536);close(pair[1]);_exit(0);
 }
 close(pair[1]);bt_fd=pair[0];bt_send_timeout_ms=5000;unsigned char b[65536];memset(b,0x5a,sizeof(b));
 uint64_t start=clock_ms();assert(!bt_send(b,sizeof(b)));assert(clock_ms()-start>=600);bt_close();assert(bt_send_timeout_ms==300);
 int status;assert(waitpid(child,&status,0)==child&&WIFEXITED(status)&&!WEXITSTATUS(status));
 assert(!socketpair(AF_UNIX,SOCK_STREAM,0,pair));bt_fd=pair[0];bt_send_timeout_ms=5000;
 while(send(pair[0],b,sizeof(b),MSG_DONTWAIT)>0){}
 start=clock_ms();assert(bt_send(b,1)<0);assert(clock_ms()-start>=4900&&clock_ms()-start<5600);
 stopping=1;start=clock_ms();assert(bt_send(b,1)<0);assert(clock_ms()-start<50);stopping=0;bt_close();close(pair[1]);
}
int main(void){
 snprintf(socket_path,sizeof(socket_path),"/tmp/zx-pan-pcm-test-%ld",(long)getpid());
 run(true);run(false);stereo_channels();backpressure();puts("PAN PCM: ACK, format, mono, transient backpressure, bounded timeout and cancellation PASS");return 0;
}
