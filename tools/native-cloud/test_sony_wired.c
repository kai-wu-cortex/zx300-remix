/* SPDX-License-Identifier: MIT. Host test of the real C transition and Rust
 * publication policy. No device, codec, network or audio service required. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include "playback_session.h"
#include "stock_route.h"

static struct {
    bool waiting,ended,offline,stream_failed,pcm4_open;
    unsigned player,elapsed,received,total,start_seek;
    struct {int pid;} stream;
    uint32_t sony_ready,sony_sequence;
    char stream_path[64],message[180];
} native;
static struct {int pid;char path[64],id[20];bool committed;} cache_saves[2];
static bool wireless,announced,reject_save;
static unsigned saves,failures;
static const char *track;
static const char *native_song(void){return track;}
static const char *nstr(const char *song,const char *key){assert(!strcmp(key,"id"));return song;}
static bool native_id(const char *id){return !strcmp(id,"123");}
static bool native_announced(void){return announced;}
static bool native_wireless_audio(void){return wireless;}
static void native_decoder_failure(const char *message){
    assert(*message);native.waiting=false;failures++;
}
static void native_save_audio(const char *path,const char *song,int slot){
    assert(slot==0&&!cache_saves[slot].pid&&path==native.stream_path&&song==track);
    saves++;
    if(reject_save)return;
    strcpy(cache_saves[slot].id,song);
    strcpy(cache_saves[slot].path,path);
    cache_saves[slot].pid=42;
}
#include "sony_wired.h"

static void setup(void){
    memset(&native,0,sizeof(native));memset(cache_saves,0,sizeof(cache_saves));
    track="123";wireless=reject_save=false;announced=true;
    failures=saves=0;native.waiting=true;native.total=native.received=500;
    strcpy(native.stream_path,"stream-123-66.mp3");
}
static void assert_refusal(void){
    sony_prepare_file(1);
    assert(failures==1&&!saves&&!native.sony_ready&&!native.waiting);
}
int main(void){
    assert(!strcmp(stock_route(true,"wired"),"stock-wired"));
    assert(!strcmp(stock_route(true,"balanced"),"stock-balanced"));
    assert(!strcmp(stock_route(false,"sony-bluetooth"),"sony-bluetooth"));
    assert(!strcmp(stock_route(false,"pan-bluetooth"),"pan-bluetooth"));
    assert(!stock_route(false,"wired")&&!stock_route(false,"balanced"));
    assert(!stock_route(true,"pan-bluetooth")&&!stock_route(true,"sony-bluetooth"));
    assert(!stock_route(true,"")&&!stock_route(false,NULL));
    assert(!stock_prefix_ready(1,0)&&!stock_prefix_ready(3,1));
    assert(!stock_prefix_ready(16383,0)&&stock_prefix_ready(16384,0));
    assert(stock_prefix_ready(12000,1));
    assert(stock_event(STOCK_NONE,true,false,false)==STOCK_NONE);
    assert(stock_event(STOCK_PENDING,false,false,false)==STOCK_PENDING);
    assert(stock_event(STOCK_PENDING,true,false,false)==STOCK_MP3);
    assert(stock_event(STOCK_PENDING,false,true,false)==STOCK_FLAC);
    assert(stock_event(STOCK_MP3,false,true,false)==STOCK_MISSING);
    assert(stock_event(STOCK_PENDING,false,false,true)==STOCK_MISSING);
    setup();native.offline=true;native.sony_sequence=UINT32_MAX;
    sony_prepare_file(1);
    assert(!saves&&!failures&&native.sony_ready==1&&!native.waiting&&!native.ended);
    setup();native.stream.pid=55;
    sony_prepare_file(-2);sony_prepare_file(0);sony_prepare_file(1);
    assert(native.waiting&&!native.sony_ready&&!saves&&!failures);
    native.stream.pid=0;sony_prepare_file(1);sony_prepare_file(1);
    assert(native.waiting&&saves==1&&cache_saves[0].pid&&!native.sony_ready);
    cache_saves[0].pid=0;cache_saves[0].committed=true;
    sony_prepare_file(1);
    assert(native.sony_ready&&!native.waiting&&!failures&&saves==1);
    setup();cache_saves[0].pid=17;sony_prepare_file(1);
    assert(!saves&&!failures&&native.waiting&&!native.sony_ready);
    /* The promoted prefetch writer owns the result, including failure. */
    setup();strcpy(cache_saves[1].path,native.stream_path);strcpy(cache_saves[1].id,track);
    cache_saves[1].pid=17;sony_prepare_file(1);
    assert(!saves&&!failures&&native.waiting&&!native.sony_ready);
    cache_saves[1].pid=0;assert_refusal();
    setup();strcpy(cache_saves[1].path,native.stream_path);strcpy(cache_saves[1].id,"124");
    cache_saves[1].committed=true;sony_prepare_file(1);
    assert(saves==1&&!native.sony_ready);
    setup();reject_save=true;sony_prepare_file(1);assert(saves&&failures&&!native.sony_ready);
    setup();native.received--;assert_refusal();
    setup();announced=false;assert_refusal();
    setup();wireless=true;assert_refusal();
    setup();native.pcm4_open=true;assert_refusal();
    setup();native.player=7;assert_refusal();
    setup();track="";assert_refusal();

    struct playback_session full={0},stream={0};
    for(unsigned i=0;i<=13;i++){
        assert(!playback_stalled_for_source(&full,i*30000,PB_STARTING,0,i,true));
        assert(playback_stalled(&stream,i*30000,PB_STARTING,0,i)==(i>=6));
    }
    assert(playback_stalled_for_source(&full,390000+PB_START_TIMEOUT,PB_STARTING,0,13,true));
    puts("PASS wired file handoff, async saves, output exclusion and progress deadlines");
    return 0;
}
