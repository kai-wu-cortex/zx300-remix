/* SPDX-License-Identifier: MIT. Exercise the real writer without opening audio. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#ifndef ESTRPIPE
#define ESTRPIPE 86
#endif
typedef long snd_pcm_sframes_t;
enum { SND_PCM_STATE_SETUP=1 };
static int pcm=1,stopping,state,prepare_error,recover_error,wait_result;
static unsigned calls,reports,az_drops,recovered;
static uint64_t t;
static uint64_t clock_ms(void){return t;}
static int snd_pcm_state(int f){assert(f==pcm);return state;}
static int snd_pcm_prepare(int f){assert(f==pcm);state=0;return prepare_error;}
static int snd_pcm_recover(int f,int err,int silent){
    assert(f==pcm&&silent&&(err==-EPIPE||err==-ESTRPIPE));recovered++;return recover_error;
}
static int snd_pcm_wait(int f,int ms){assert(f==pcm&&ms==20);return wait_result;}
static unsigned char *expected;
static int results[16];
static unsigned stride;
static snd_pcm_sframes_t snd_pcm_writei(int f,const void *p,unsigned n){
    assert(f==pcm&&p==expected&&n&&calls<16);
    int r=results[calls++];
    if(r>0){assert((unsigned)r<=n);expected+=r*stride;}
    return r;
}
static void wired_report(void){reports++;}
#include "wired_pcm.h"
static void setup(void *block,unsigned bytes,unsigned channels){
    wired=(struct wired_state){.rate=48000,.channels=channels,.bytes=bytes,.fade=4,.progress=4};
    expected=block;stride=bytes*channels;calls=reports=recovered=az_drops=0;
    wait_result=1;stopping=prepare_error=recover_error=state=0;
    memset(results,0,sizeof(results));
}
int main(void){
    int16_t mono[8]={-32768,1,2,3,4,5,6,7},copy[8];
    memcpy(copy,mono,sizeof(copy));setup(mono,2,1);
    results[0]=-EINTR;results[1]=2;results[2]=-EAGAIN;results[3]=6;
    assert(wired_write(mono,8)==8&&!memcmp(copy,mono,sizeof(copy))&&!reports);
    int16_t stereo[16];for(int i=0;i<16;i++)stereo[i]=i%2?-16000:16000;
    setup(stereo,2,2);results[0]=2;results[1]=-EPIPE;results[2]=1;results[3]=-EAGAIN;results[4]=5;
    assert(wired_write(stereo,8)==8&&wired.xruns==1&&recovered==1&&az_drops==1);
    assert(stereo[0]==16000&&stereo[4]==0&&stereo[5]==0&&stereo[6]==4000&&stereo[7]==-4000&&stereo[12]==16000);
    int32_t flac[12];for(int i=0;i<12;i++)flac[i]=i%2?INT32_MIN:INT32_MAX;
    setup(flac,4,2);results[0]=-EAGAIN;wait_result=-ESTRPIPE;results[1]=2;results[2]=4;
    assert(wired_write(flac,2)==2&&wired.suspends==1&&reports==1);
    assert(wired_write(flac+4,4)==4&&flac[0]==0&&flac[1]==0&&flac[5]==INT32_MIN/2&&flac[9]==INT32_MIN);
    setup(mono,2,1);for(int i=0;i<4;i++)results[i]=-EPIPE;
    assert(wired_write(mono,8)<0&&reports==4&&recovered==3);
    t+=2200;assert(!wired_fault(-ESTRPIPE)&&wired.burst==1);
    setup(mono,2,1);results[0]=-EPIPE;recover_error=-1;assert(wired_write(mono,8)<0);
    setup(mono,2,1);state=SND_PCM_STATE_SETUP;prepare_error=-1;assert(wired_write(mono,8)<0&&!calls);
    setup(mono,2,1);state=SND_PCM_STATE_SETUP;results[0]=8;assert(wired_write(mono,8)==8&&!mono[0]);
    setup(mono,2,1);stopping=1;assert(!wired_write(mono,8)&&!calls);
    puts("PCM short writes, partial recovery, 16/32-bit ramps, suspend, retry bounds and stop passed");
    return 0;
}
