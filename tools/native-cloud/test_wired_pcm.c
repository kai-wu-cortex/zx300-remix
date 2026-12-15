/* SPDX-License-Identifier: MIT. Exercise the real writer without opening audio. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#ifndef ESTRPIPE
#define ESTRPIPE 86
#endif
typedef long snd_pcm_sframes_t;
enum { SND_PCM_STATE_PREPARED=0,SND_PCM_STATE_SETUP=1,SND_PCM_STATE_RUNNING=2,SND_PCM_STATE_DRAINING=3,SND_PCM_STATE_XRUN=4 };
static int pcm=1,stopping,state,prepare_error,recover_error,wait_result;
static unsigned calls,reports,az_drops,recovered;
static unsigned prepared,resumed,resume_busy,stop_during_resume;
static int resume_result;
static int idle_value=1,idle_reads,idle_writes,guard_error;
static unsigned delay_start;
static int lp_idle_read(void){idle_reads++;return idle_value;}
#ifdef ZX_TEST_PCM4_ULP
static bool lp_idle_load(const char *path,char *text,size_t cap){
    assert(!strcmp(path,"/sys/power/dpidle_state"));
    if(guard_error)return false;
    return snprintf(text,cap,"dpidle_mode=1\n")>0;
}
static bool lp_idle_all_closed(void){return state==SND_PCM_STATE_SETUP;}
static bool pcm4_mode_write(const char *text){(void)text;idle_writes++;return false;}
#define ZX_PCM4_MODE_TEST
#include "pcm4_mode_lease.h"
static struct pcm4_mode_lease guard;
static void pcm4_guard_begin(struct pcm4_mode_lease *g){
    *g=(struct pcm4_mode_lease){.generation=1,.active=true,.ready=true,.pending=true};
}
static void wired_guard_restart(void){pcm4_mode_restart(&guard);}
static bool wired_guard_check(void){
    return pcm4_mode_after_start(&guard,state==SND_PCM_STATE_RUNNING||state==SND_PCM_STATE_DRAINING);
}
#else
static bool pcm4_idle_disable(void){idle_writes++;if(guard_error)return false;idle_value=0;return true;}
#define ZX_PCM4_GUARD_TEST
#include "pcm4_idle_guard.h"
static struct pcm4_idle_guard guard;
static void wired_guard_restart(void){pcm4_guard_restart(&guard);}
static bool wired_guard_check(void){
    return pcm4_guard_after(&guard,state==SND_PCM_STATE_RUNNING||state==SND_PCM_STATE_DRAINING);
}
#endif
static void start_pcm(void){state=SND_PCM_STATE_RUNNING;idle_value=1;}
static uint64_t t;
static uint64_t clock_ms(void){return t;}
static snd_pcm_sframes_t queued;
static int delay_error;
static int snd_pcm_delay(int f,snd_pcm_sframes_t *out){
    assert(f==pcm);*out=queued;return delay_error;
}
static uint64_t drain_at;
static int snd_pcm_state(int f){
    assert(f==pcm);
    if(state==SND_PCM_STATE_DRAINING&&t>=drain_at){state=SND_PCM_STATE_SETUP;idle_value=0;}
    return state;
}
static int snd_pcm_prepare(int f){assert(f==pcm);prepared++;state=0;return prepare_error;}
static int snd_pcm_recover(int f,int err,int silent){
    assert(f==pcm&&silent&&err==-EPIPE);recovered++;state=SND_PCM_STATE_PREPARED;return recover_error;
}
static int snd_pcm_resume(int f){
    assert(f==pcm&&resumed<100);resumed++;
    int rc=resumed<=resume_busy?-EAGAIN:resume_result;
    if(rc>=0)start_pcm();
    return rc;
}
static int mock_sleep(unsigned usec){
    assert(usec>0&&usec<=20000);
    t+=usec/1000;
    if(stop_during_resume)stopping=1;
    return 0;
}
#define usleep mock_sleep
static int snd_pcm_wait(int f,int ms){
    assert(f==pcm&&ms==20);
    if(!wait_result)t+=ms;
    return wait_result;
}
static unsigned char *expected;
static int results[96];
static unsigned stride;
static snd_pcm_sframes_t snd_pcm_writei(int f,const void *p,unsigned n){
    assert(f==pcm&&p==expected&&n&&calls<sizeof(results)/sizeof(results[0]));
    int r=results[calls++];
    if(r>0){assert((unsigned)r<=n);expected+=r*stride;}
    if(r>0&&state==SND_PCM_STATE_PREPARED&&calls>delay_start)start_pcm();
    return r;
}
static void wired_report(void){reports++;}
static int drain_busy,drains,stop_after,jack_until,drop_count,drain_error;
static int snd_pcm_drain(int f){
    assert(f==pcm);
    drains++;
    if(drains==stop_after)stopping=1;
    if(drain_error)return drain_error;
    if(state==SND_PCM_STATE_PREPARED)start_pcm();
    if(state==SND_PCM_STATE_RUNNING){
        if(!drain_busy){state=SND_PCM_STATE_SETUP;idle_value=0;return 0;}
        state=SND_PCM_STATE_DRAINING;
        drain_at=t+10*drain_busy;
    }
    /* Sony pcm_native.c returns EAGAIN for every nonblocking DRAIN,
     * even when the IRQ has since transitioned the stream to SETUP. */
    return -EAGAIN;
}
static int jack_current(void){return drains<jack_until;}
static int jack_lost(void){return -ENODEV;}
static void wired_drop(void){drop_count++;}
#include "wired_pcm.h"
static void setup(void *block,unsigned bytes,unsigned channels){
    wired=(struct wired_state){.rate=48000,.channels=channels,.bytes=bytes,.fade=4,.progress=4};
    expected=block;stride=bytes*channels;calls=reports=recovered=az_drops=0;
    prepared=resumed=resume_busy=stop_during_resume=0;resume_result=0;
    wait_result=1;stopping=prepare_error=recover_error=state=0;
    idle_value=1;idle_reads=idle_writes=guard_error=0;delay_start=0;pcm4_guard_begin(&guard);
    memset(results,0,sizeof(results));
}
static void test_wait_without_progress(void){
    int16_t mono[8]={0};
    /* A wedged PCM returns zero or EAGAIN, wait times out, and the next
     * write stalls again. Late success must not mask a dead output. */
    setup(mono,2,1);wait_result=0;
    for(unsigned i=0;i<75;i++)results[i]=i%2?-EAGAIN:0;
    results[75]=8;
    uint64_t start=t;
    assert(wired_write(mono,8)==-ETIMEDOUT&&t-start<=1000&&!wired.xruns&&!wired.suspends);
    /* Neither recovering a fault nor entering resume counts as PCM progress. */
    setup(mono,2,1);wait_result=0;results[30]=-EPIPE;results[31]=-ESTRPIPE;
    resume_busy=30;results[32]=8;start=t;
    assert(wired_write(mono,8)<0&&t-start<=1000&&wired.xruns==1&&wired.suspends==1);
    /* The budget applies between accepted frames, not to the whole block. */
    setup(mono,2,1);wait_result=0;
    results[30]=2;results[61]=6;
    assert(wired_write(mono,8)==8&&calls==62);
}
static void test_bounded_suspend(void){
    int16_t mono[8]={8000,8000,8000,8000,8000,8000,8000,8000};
    setup(mono,2,1);results[0]=2;results[1]=-ESTRPIPE;results[2]=6;resume_busy=2;
    assert(wired_write(mono,8)==8&&wired.suspends==1&&resumed==3&&!prepared);
    assert(mono[1]==8000&&mono[2]==0&&mono[3]==2000&&mono[6]==8000);
    setup(mono,2,1);results[0]=-ESTRPIPE;results[1]=8;resume_result=-ENOSYS;
    assert(wired_write(mono,8)==8&&prepared==1);
    setup(mono,2,1);results[0]=-ESTRPIPE;resume_result=-ENOSYS;prepare_error=-1;
    assert(wired_write(mono,8)<0&&calls==1);
    setup(mono,2,1);results[0]=-ESTRPIPE;results[1]=8;resume_busy=75;
    uint64_t start=t;
    assert(wired_write(mono,8)<0&&t>start&&t-start<=1000&&calls==1&&!prepared);
    setup(mono,2,1);results[0]=2;results[1]=-ESTRPIPE;results[2]=6;
    resume_busy=75;stop_during_resume=1;
    assert(wired_write(mono,8)==2&&stopping&&calls==2&&resumed==1&&!prepared);
}
static void test_drain(void){
    pcm4_guard_begin(&guard);state=SND_PCM_STATE_PREPARED;guard_error=0;
    wired.buffer_ms=240;drains=drop_count=stopping=0;
    jack_until=100;drain_busy=22;
    uint64_t start=t;
    assert(!wired_refill()&&drains==1&&drop_count==1&&t-start==220);
    assert(idle_value==0&&!guard.pending);
    drains=0;drain_busy=70;start=t;start_pcm();
    assert(wired_refill()==-ETIMEDOUT&&t-start==540&&drop_count==2);
    drains=0;jack_until=1;start_pcm();
    assert(wired_refill()==-ENODEV&&drains==1&&drop_count==3);
    drains=0;jack_until=100;stop_after=1;start_pcm();
    assert(!wired_refill()&&drains==1&&drop_count==4);
    pcm=0;stopping=0;
    assert(!wired_refill()&&drains==1&&drop_count==4);
    pcm=1;stop_after=0;drains=0;start_pcm();drain_busy=47;wired.buffer_ms=500;start=t;
    assert(!wired_finish()&&drains==1&&t-start==470&&state==SND_PCM_STATE_SETUP);
    drains=0;start_pcm();drain_busy=0;
    assert(!wired_finish()&&drains==1);
    drains=0;start_pcm();drain_error=-ENODEV;
    assert(wired_finish()==-ENODEV&&drains==1);
    drains=drain_error=0;state=SND_PCM_STATE_XRUN;
    assert(wired_finish()<0&&!drains);
}
static void test_start_guard(void){
    int16_t data[16]={0};
    setup(data,2,1);delay_start=2;results[0]=2;results[1]=2;results[2]=4;results[3]=8;
    assert(wired_write(data,2)==2&&!idle_reads&&!idle_writes);
    assert(wired_write(data+2,2)==2&&!idle_reads&&!idle_writes);
#ifdef ZX_TEST_PCM4_ULP
    assert(wired_write(data+4,4)==4&&idle_reads==1&&!idle_writes&&idle_value==1);
    assert(wired_write(data+8,8)==8&&idle_reads==1&&!idle_writes);
#else
    assert(wired_write(data+4,4)==4&&idle_reads==2&&idle_writes==1&&idle_value==0);
    assert(wired_write(data+8,8)==8&&idle_reads==2&&idle_writes==1);
#endif
    /* setup/prepare, xrun/prepare and suspend/resume each cause a new START. */
    setup(data,2,1);state=SND_PCM_STATE_SETUP;results[0]=2;results[1]=-EPIPE;results[2]=2;
    results[3]=-ESTRPIPE;results[4]=12;
#ifdef ZX_TEST_PCM4_ULP
    assert(wired_write(data,16)==16&&idle_reads==3&&!idle_writes&&idle_value==1);
#else
    assert(wired_write(data,16)==16&&idle_writes==3&&idle_value==0);
#endif
    setup(data,2,1);guard_error=1;results[0]=16;
    assert(wired_write(data,16)==-EIO&&guard.failed&&calls==1);
    setup(data,2,1);state=SND_PCM_STATE_PREPARED;guard_error=1;
    drains=0;drain_busy=2;stop_after=0;jack_until=100;wired.buffer_ms=240;
    assert(wired_refill()==-EIO&&guard.failed&&drains==1);
    setup(data,2,1);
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
    t+=2200;assert(!wired_fault(-ESTRPIPE,t)&&wired.burst==1);
    setup(mono,2,1);results[0]=-EPIPE;recover_error=-1;assert(wired_write(mono,8)<0);
    setup(mono,2,1);state=SND_PCM_STATE_SETUP;prepare_error=-1;assert(wired_write(mono,8)<0&&!calls);
    setup(mono,2,1);state=SND_PCM_STATE_SETUP;results[0]=8;assert(wired_write(mono,8)==8&&!mono[0]);
    setup(mono,2,1);stopping=1;assert(!wired_write(mono,8)&&!calls);
    test_bounded_suspend();
    test_wait_without_progress();
    test_start_guard();
    /* Position reflects the audible frame, even with a one-second ring. */
    queued=44104;assert(wired_played(88200)==44096);
    assert(wired_played(3000)==0);
    queued=-1;assert(wired_played(88200)==88200);
    delay_error=-EIO;queued=1000;assert(wired_played(88200)==88200);
    delay_error=0;pcm=0;assert(wired_played(88200)==88200);pcm=1;
    test_drain();
    puts("PCM short writes, 16/32-bit ramps, bounded stalls, suspend recovery and stop passed");
    return 0;
}
