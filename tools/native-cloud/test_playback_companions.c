/* SPDX-License-Identifier: MIT. Simulate only the network and child boundary. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#ifdef ZX300_RUST_LITE
#include "rust-lite/policy.h"
#endif
#define NETEASE_KEEP_SONGS 1
#ifndef ZX_NO_SONY_LAB_TEST
#define ZX_SONY_CATALOG_LAB 1
#endif
#define MEDIA_ART 1
#define MEDIA_PLAY 1
struct job {int pid;char arg[20];};
static struct {
    bool active,art_ready,offline,offline_only,waiting,buffering,download_recovering;
    bool output_resume,stream_failed,clearing,ended,liked,announced;
    unsigned elapsed,total,received,art_attempts;
    uint64_t art_retry_at,art_last_attempt;
    int player;
    char lrc[20];
    struct job jobs[5],stream,prefetch;
} native;
static struct {int pid;unsigned count;} media;
static const char *track="123";
static int duration=200000;
static uint64_t clock_ms=1000;
static uint64_t now(void){return clock_ms;}
static const char *native_song(void){return track;}
static const char *nstr(const char *song,const char *key){assert(!strcmp(key,"id"));return song;}
static int nint(const char *song,const char *key){assert(song&&!strcmp(key,"duration"));return duration;}
static bool native_id(const char *id){return *id&&strlen(id)<=18&&strspn(id,"0123456789")==strlen(id);}
static bool native_bluetooth(void){return false;}
static bool media_waiting(const char *id,int part){(void)id;(void)part;return media.count!=0;}
static bool media_offer(const char *id,unsigned owner){
    assert(!strcmp(id,track)&&owner==MEDIA_PLAY);media.count++;return true;
}
static void native_line(const char *file,char *s,size_t n){(void)file;snprintf(s,n,"connected");}
static void native_cancel(int *pid){*pid=0;}
static unsigned starts[5];
static bool fail_lyrics;
static bool native_job_start(int slot,const char *kind,const char *verb,const char *id,bool network){
    assert(!network&&kind&&verb&&!strcmp(id,track)&&!native.jobs[slot].pid);
    starts[slot]++;
    if(slot==2&&fail_lyrics)return false;
    native.jobs[slot].pid=slot;
    snprintf(native.jobs[slot].arg,sizeof(native.jobs[slot].arg),"%s",id);
    return true;
}
static void native_lookup_like(const char *id){native_job_start(3,"liked","ui-liked",id,false);}
static bool low_memory;
static bool native_memory_busy(void){return low_memory;}
#ifdef ZX_SONY_CATALOG_LAB
static bool sony_busy,sony_clock_good;
static unsigned sony_elapsed;
static bool online_busy(void){return sony_busy;}
static bool online_prefetch_position(unsigned *elapsed,int *observed_duration){
    if(!sony_clock_good)return false;
    *elapsed=sony_elapsed;*observed_duration=duration;return true;
}
#endif
#include "playback_companions.h"
static void idle(void){for(int i=1;i<=3;i++)assert(!native.jobs[i].pid);}
static void fresh(void){
    memset(&native,0,sizeof(native));memset(&media,0,sizeof(media));
    memset(starts,0,sizeof(starts));native_companion_reset();
    track="123";duration=200000;clock_ms=1000;low_memory=fail_lyrics=false;
#ifdef ZX_SONY_CATALOG_LAB
    sony_busy=sony_clock_good=false;sony_elapsed=0;
#endif
    native.active=native.announced=true;native.player=10;native.stream.pid=7;
    native.total=8000000;native.received=400000;
}
static void waiting_metadata(void){
    fresh();native.player=0;native.waiting=true;native.announced=false;
    native_companion_begin(track);native_companion_tick();idle();
    native.announced=true;low_memory=true;native_companion_tick();idle();
    low_memory=false;native_companion_tick();native_companion_tick();
    assert(native.jobs[1].pid&&!native.jobs[2].pid&&!native.jobs[3].pid);
    native.jobs[1].pid=0;native.art_ready=true;native_companion_tick();
    assert(native.jobs[2].pid&&!native.jobs[3].pid);
    /* No decoder and no pending start is not an eligible playback owner. */
    fresh();native.player=0;native_companion_begin(track);native_companion_tick();idle();
}
static void sony_metadata(void){
#ifdef ZX_SONY_CATALOG_LAB
    fresh();native.player=0;native.waiting=true;sony_busy=true;
    native_companion_begin(track);native_companion_tick();idle();
    sony_clock_good=true;sony_elapsed=70000;native_companion_tick();idle();
    native.received=3200000;native_companion_tick();native_companion_tick();
    assert(native.jobs[1].pid&&!native.jobs[2].pid&&!native.jobs[3].pid);
    native.jobs[1].pid=0;native.art_ready=true;native.received=native.total;native.stream.pid=0;
    /* A stale/draining/quarantined session does not gain metadata admission
     * just because the producer has finished. */
    sony_clock_good=false;native_companion_tick();idle();
    sony_clock_good=true;native_companion_tick();assert(native.jobs[2].pid);
#endif
}
static void lyric_retries(void){
    fresh();native.art_ready=true;fail_lyrics=true;
    native_companion_begin(track);native_companion_tick();assert(starts[2]==1);
    native.jobs[3].pid=0;
    for(clock_ms=1001;clock_ms<6000;clock_ms++)native_companion_tick();
    assert(starts[2]==1);
    native_companion_tick();assert(starts[2]==2);
    for(clock_ms=6001;clock_ms<16000;clock_ms++)native_companion_tick();
    assert(starts[2]==2);idle();
    fresh();native.art_ready=true;native_companion_begin(track);native_companion_tick();
    assert(native.jobs[2].pid&&starts[2]==1);
    native.jobs[2].pid=0;native_companion_tick();assert(starts[2]==1);
    native.jobs[3].pid=0;clock_ms=6000;native_companion_tick();
    assert(native.jobs[2].pid&&starts[2]==2);
    native.jobs[2].pid=0;strcpy(native.lrc,"retried lyric");native_companion_tick();idle();
    /* Deferred retries belong to the old selection, never a new queue ID. */
    fresh();native.art_ready=true;fail_lyrics=true;native_companion_begin(track);native_companion_tick();
    native.jobs[3].pid=0;track="456";clock_ms=6000;native_companion_tick();
    assert(starts[2]==1);idle();
}
int main(int argc,char **argv){
    if(argc==2){
        if(!strcmp(argv[1],"waiting"))waiting_metadata();
        else if(!strcmp(argv[1],"sony"))sony_metadata();
        else if(!strcmp(argv[1],"lyrics"))lyric_retries();
        else return 2;
        return 0;
    }
    waiting_metadata();sony_metadata();lyric_retries();
    fresh();memset(&native,0,sizeof(native));native_companion_reset();
    native.active=true;native.waiting=true;native.stream.pid=7;
    /* A UI art retry must not race the first audio URL or the initial fill. */
    native_art_start();idle();
    native_companion_begin(track);native_companion_tick();idle();
    assert(native_companion_art_pending());
    native.player=10;native.waiting=false;native.announced=true;native.total=8000000;native.received=65536;
    native_companion_tick();idle();
    /* 320 kbps, ten seconds of contiguous lead. An in-progress media writer,
     * underrun, reconnect, next-track prefetch or another command wins. */
    native.received=400000;
    low_memory=true;native_companion_tick();assert(!native_art_start());idle();
    native.offline=true;assert(!native_art_start());native.offline=false;
    assert(!native.art_attempts&&native_companion_art_pending());
    low_memory=false;
    media.pid=8;native_companion_tick();idle();media.pid=0;
    native.buffering=true;native_companion_tick();idle();native.buffering=false;
    native.download_recovering=true;native_companion_tick();idle();native.download_recovering=false;
    native.prefetch.pid=11;native_companion_tick();idle();native.prefetch.pid=0;
    native.jobs[0].pid=4;native_companion_tick();idle();native.jobs[0].pid=0;
    native_companion_tick();native_companion_tick();
    assert(native.jobs[1].pid&&!native.jobs[2].pid&&!native.jobs[3].pid);
    native.jobs[1].pid=0;native.art_ready=true;
    /* After a seek a sparse file's nominal length is not usable lead. */
    native.elapsed=70000;native_companion_tick();idle();
    native.received=3200000;native_companion_tick();native_companion_tick();
    assert(!native.jobs[1].pid&&native.jobs[2].pid&&!native.jobs[3].pid);
    native.jobs[2].pid=0;native_companion_tick();assert(native.jobs[3].pid);
    native_companion_liked("456",true);assert(!native.liked&&native.jobs[3].pid);
    native_companion_liked("123",true);assert(native.liked);idle();
    native_companion_tick();idle();
    /* The manual result must also supersede an unstarted lookup. Cached
     * companions are never fetched again. */
    strcpy(native.lrc,"cached");native_companion_begin(track);
    native_companion_liked(track,false);native_companion_tick();assert(!native.liked);idle();
    /* Replacing a queue cannot apply the old deferred work to another ID. */
    native.art_ready=false;native_companion_begin(track);
    track="456";native_companion_tick();idle();assert(!native_companion_art_pending());
    /* Unknown duration waits for the producer before sharing bandwidth. */
    duration=0;native_companion_begin(track);native_companion_tick();idle();
    native.received=native.total;native.stream.pid=0;native_companion_tick();
    assert(native.jobs[1].pid&&!strcmp(native.jobs[1].arg,track));
    native.jobs[1].pid=0;native.art_ready=true;native_companion_tick();
    assert(native.jobs[3].pid&&!native.jobs[2].pid);
    native.jobs[3].pid=0;native_companion_tick();idle();
    native.offline=true;native.art_ready=false;native.art_attempts=0;native.jobs[4].pid=11;
    assert(!native_art_start()&&media.count==1&&!native.art_attempts);
    native.jobs[4].pid=0;assert(!native_art_start()&&media.count==1);idle();
    media.count=0;assert(native_art_start()&&native.art_attempts==1);
    puts("audio priority, serial metadata, sparse seeks and manual likes passed");
    return 0;
}
