/* SPDX-License-Identifier: MIT */
#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <signal.h>
#include <unistd.h>
#include <poll.h>
#include <time.h>
#define MINIMP3_MAX_SAMPLES_PER_FRAME 2304
static volatile sig_atomic_t stopping;
static uint64_t clock_ms(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
#include "sony_bt_pcm.h"
int main(void){
 unsigned char h[36];bt_header(h,44100);
 const unsigned char expected[36]={1,0,0,0,28,0,0,0,0,0,0,0,2,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,16,0,0,0,0x44,0xac,0,0};
 assert(!memcmp(h,expected,36));assert(bt_open(22050)<0&&bt_fd<0);
 assert(bt_sample(32767,0)==0&&bt_sample(-32768,120)==-32768&&bt_sample(32767,60)==8191);
 int fd[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,fd));bt_fd=fd[0];
 int16_t mono[441],out[882];for(int i=0;i<441;i++)mono[i]=i-220;
 uint64_t start=clock_ms();for(int n=0;n<6;n++){
  assert(bt_write(mono,441,1,44100,120)==441);assert(read(fd[1],out,sizeof(out))==sizeof(out));
  for(int i=0;i<441;i++)assert(out[2*i]==mono[i]&&out[2*i+1]==mono[i]);
 }assert(clock_ms()-start>=45&&clock_ms()-start<500);
 int16_t stereo[882];for(int i=0;i<441;i++){stereo[2*i]=(int16_t)(i*13);stereo[2*i+1]=(int16_t)(-i*7);}
 assert(bt_write(stereo,441,2,44100,120)==441);assert(read(fd[1],out,sizeof(out))==sizeof(out));assert(!memcmp(stereo,out,sizeof(out)));
 close(fd[1]);assert(bt_write(mono,441,1,44100,120)<0);bt_close();assert(bt_fd==-1&&bt_due==0);
 assert(!socketpair(AF_UNIX,SOCK_STREAM,0,fd));bt_fd=fd[0];
 char block[4096]={0};while(send(fd[0],block,sizeof(block),MSG_DONTWAIT)>0){}
 start=clock_ms();assert(bt_send(block,sizeof(block))<0);assert(clock_ms()-start<600);
 bt_close();close(fd[1]);puts("Sony PCM: wire header, gain, mono, pacing, disconnect and bounded backpressure passed");
}
