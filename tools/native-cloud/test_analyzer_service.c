/* SPDX-License-Identifier: MIT. Exercise the production consumer and JSON
 * using a virtual clock and an in-memory datagram queue. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include "cJSON.h"
#include "analyzer_packet.h"
enum { MSG_DONTWAIT=1, MSG_NOSIGNAL=2, PB_SEEK=0 };
static struct {
    int active,player,paused,buffering,waiting,offline;
    unsigned total,received,elapsed;
    unsigned lead_bytes;
    uint64_t lead_at;
    int pcm4_open,pcm4_stalled,jack_lost;
    struct {unsigned pending;} session;
} native;
static unsigned az_generation;
static int az_fd=5;
static uint64_t clock_value=2000,lease;
static struct az_packet queued;
static unsigned remaining;
static uint64_t now(void){return clock_value;}
static int wireless;
static int native_wireless_audio(void){return wireless;}
static const char *native_output(void){return "balanced";}
static int native_song(void){return 0;}
static int nint(int song,const char *key){(void)song;(void)key;return 240000;}
static int test_send(int fd,const void *p,size_t len,int flags){
    assert(fd==az_fd&&len==sizeof(lease)&&(flags&MSG_DONTWAIT));memcpy(&lease,p,len);return (int)len;
}
static int test_recv(int fd,void *p,size_t capacity,int flags){
    assert(fd==az_fd&&(flags&MSG_DONTWAIT));
    if(!remaining)return -1;
    remaining--;queued.seq++;
    size_t len=offsetof(struct az_packet,data)+queued.frames*2*sizeof(int32_t);
    if(len>capacity)len=capacity;
    memcpy(p,&queued,len);return (int)len;
}
#define send test_send
#define recv test_recv
#include "analyzer_service.h"
/* Both the diagnostic C build and the Rust launcher must send the same
 * compact signed decimals. Check all three wire shapes, including the
 * longest possible row, without depending on the DSP or sample clock. */
static void test_wire_arrays(void){
    static const unsigned sizes[]={AZ_BANDS,218,2*AZ_TRACE};
    for(size_t k=0;k<sizeof(sizes)/sizeof(sizes[0]);k++){
        for(int constant=0;constant<2;constant++){
            unsigned count=sizes[k];int values[AZ_TRACE*2];
            char expected[AZ_TRACE*2*5+2];size_t cursor=0;
            for(unsigned i=0;i<count;i++){
                values[i]=constant?-120:(int)((i*73)%256)-128;
                int n=snprintf(expected+cursor,sizeof(expected)-cursor,"%c%d",i?',':'[',values[i]);
                assert(n>0&&n<=5);cursor+=(size_t)n;
            }
            expected[cursor++]=']';expected[cursor]=0;
            cJSON *obj=cJSON_CreateObject();assert(obj);
            az_array(obj,"bins",values,count);
            cJSON *field=cJSON_GetObjectItem(obj,"bins");
            assert(cJSON_IsRaw(field)&&!strcmp(field->valuestring,expected));
            cJSON_Delete(obj);
        }
    }
}
static cJSON *report(int live){
    char *s=az_report();assert(s);cJSON *j=cJSON_Parse(s);free(s);assert(j);
    assert(cJSON_IsTrue(cJSON_GetObjectItem(j,"live"))==live);
    return j;
}
static void check_water(const cJSON *j){
    const cJSON *water=cJSON_GetObjectItem(j,"water");
    assert(cJSON_GetArraySize(water)==218);
    unsigned i=0;
    const cJSON *value;
    cJSON_ArrayForEach(value,water){
        assert(cJSON_IsNumber(value)&&value->valuedouble==az.water[i]);
        i++;
    }
}
static void restart(void){
    az_generation++;
    cJSON_Delete(report(0));
    assert(!az.rate&&!az_q.count&&!az_q.used);
    queued.sent_ms=clock_value;
}
static void test_pacing(void){
    assert(sizeof(az_q)<=192*1024);
    restart();
    queued.frames=1152;queued.rate=44100;queued.bits=16;queued.flac=0;
    for(unsigned i=0;i<queued.frames;i++){
        queued.data[2*i]=(int32_t)(1073741824.*sin(2*AZ_PI*i/117));
        queued.data[2*i+1]=(int32_t)(536870912.*cos(2*AZ_PI*i/163));
    }
    /* Cold first batch. No fabricated frame while priming; the longest
     * measured inter-burst time must not exhaust the delivered samples. */
    remaining=11;cJSON_Delete(report(0));
    clock_value+=144;cJSON_Delete(report(0));assert(!az.ticks);
    clock_value++;cJSON_Delete(report(1));
    unsigned initial=az_display_seq;
    for(int n=1;n<=4;n++){
        clock_value+=50;cJSON_Delete(report(1));assert(az_display_seq==initial+(unsigned)n);
    }
    clock_value+=36;queued.sent_ms=clock_value;remaining=12;cJSON_Delete(report(1));
    assert(az.ticks>=27&&az_q.count>0);
    restart();
    /* The same real frames in order must give the same K-weighted levels,
     * FIR peaks, FFT, tempo and key as the unqueued DSP. Run through many
     * ring wraps and the four-second tempo acquisition interval. */
    struct az_meter reference;az_init(&reference,queued.rate);
    unsigned input=0,consumed=0,carry=0;
    for(unsigned i=0;i<100;i++){
        if(!(i%2)){
            carry+=5513;
            remaining=carry/queued.frames;carry%=queued.frames;
            queued.sent_ms=clock_value;input+=remaining*queued.frames;
            if(!i){cJSON_Delete(report(0));clock_value+=145;}
        }
        unsigned before=az_display_seq;
        cJSON *j=report(1);
        assert(az_display_seq==before+1&&az_display_stamp==clock_value);
        assert(az_q.count<=queued.rate*500/1000&&az_q.used<=AZ_CHUNKS);
        cJSON_Delete(j);
        unsigned end=input-az_q.count;
        assert(end>consumed&&end-consumed<=AZ_WORK);
        while(consumed<end){
            const int32_t *p=queued.data+(consumed++%queued.frames)*2;
            az_push(&reference,p[0]/2147483648.f,p[1]/2147483648.f,2);
        }
        az_snapshot(&reference);
        assert(!memcmp(&reference,&az,sizeof(az)));
        cJSON_Delete(report(1));assert(az_display_seq==before+1);
        clock_value+=(i%2)?63:62;
    }
    /* A stall must not create repeated artificial frames or tempo ticks. */
    clock_value+=90;cJSON_Delete(report(1));assert(!az_q.count);
    unsigned current=az_display_seq,ticks=az.ticks;
    uint64_t stamp=az_display_stamp;
    clock_value+=50;cJSON_Delete(report(1));
    assert(az_display_seq==current&&az_display_stamp==stamp&&az.ticks==ticks);
    clock_value=queued.sent_ms+500;cJSON_Delete(report(1));
    assert(az_display_seq==current&&az.ticks==ticks);
    clock_value++;cJSON_Delete(report(0));assert(!az.rate&&!az_q.count);

    /* Neither an old packet nor Bluetooth gets the longer internal window. */
    restart();clock_value+=351;remaining=12;cJSON_Delete(report(0));assert(!az_q.count&&!az.rate);
    wireless=1;restart();remaining=5;cJSON_Delete(report(1));
    clock_value+=351;cJSON_Delete(report(0));assert(!az.rate&&!az_q.count);
    wireless=0;

    /* On prefill keep recent real audio only. A single call cannot process
     * an entire 1 s burst. Neither that nor a gap is an audio DROP. */
    restart();remaining=39;cJSON_Delete(report(1));
    assert(!az_last.drops&&az_q.count==15435&&az.ticks==15);
    queued.seq+=3;remaining=1;cJSON_Delete(report(0));
    assert(!az.ticks&&az_q.count==1152);
    queued.drops++;remaining=1;cJSON_Delete(report(0));assert(az_q.count==1152);
    queued.epoch++;remaining=1;cJSON_Delete(report(0));assert(az_q.count==1152);
    queued.rate=48000;remaining=1;cJSON_Delete(report(0));assert(az_q.count==1152);
    remaining=17;cJSON_Delete(report(1));
    native.buffering=1;az_drain();native.buffering=0;assert(!az_q.count&&!az_until);
    restart();remaining=17;cJSON_Delete(report(1));
    native.session.pending=1u<<PB_SEEK;az_drain();native.session.pending=0;
    assert(!az_q.count&&!az_until&&!az.ticks);
    restart();remaining=17;cJSON_Delete(report(1));native.paused=1;
    cJSON_Delete(report(0));assert(!az_q.count&&!az_until);native.paused=0;
    remaining=5;cJSON_Delete(report(0));assert(!remaining&&!az_q.count);
    remaining=17;cJSON_Delete(report(1));clock_value--;
    cJSON_Delete(report(0));assert(!az_q.count&&!az.ticks);
    restart();remaining=17;cJSON_Delete(report(1));
    clock_value+=551;az_drain();assert(!az.rate&&!az_until&&!az_q.count);
    restart();remaining=17;cJSON_Delete(report(1));
    az_generation++;az_drain();assert(!az.rate&&!az_until&&!az_q.count);
    restart();queued.frames=1;remaining=193;
    for(int i=0;i<4;i++)az_drain();
    assert(!remaining&&az_q.count==AZ_CHUNKS&&az_q.used==AZ_CHUNKS);
    restart();queued.rate=192000;queued.frames=512;queued.flac=1;
    remaining=64;cJSON_Delete(report(1));
    assert(az_q.count==AZ_FIFO_FRAMES-AZ_WORK&&az.ticks<40);
    clock_value+=300;queued.sent_ms=clock_value;remaining=2;
    cJSON_Delete(report(1));
    assert(!az_q.count);

    /* Foreground compact spectrum clients poll at 125 ms. The normal
     * launcher also drains twice between reports without extending the lease. */
    restart();queued.rate=44100;queued.frames=1152;queued.flac=0;
    remaining=5;cJSON_Delete(report(0));clock_value+=145;
    for(unsigned i=0;i<16;i++){
        queued.sent_ms=clock_value;remaining=5;
        uint64_t tick=clock_value;
        char *s=az_view_report(AZ_SPECTRUM);cJSON *row=cJSON_Parse(s);free(s);
        assert(cJSON_IsTrue(cJSON_GetObjectItem(row,"live")));
        check_water(row);
        assert(az_until==tick+550&&az_display_stamp==tick);
        cJSON_Delete(row);
        clock_value+=50;az_drain();clock_value+=50;az_drain();
        assert(az_until==tick+550);clock_value+=25;
    }
}
int main(void){
    test_wire_arrays();
    native.active=native.player=1;native.total=100;native.received=50;native.elapsed=10000;
    queued.frames=480;queued.rate=48000;queued.channels=2;queued.bits=24;queued.flac=1;
    for(unsigned i=0;i<480;i++)
        queued.data[2*i]=queued.data[2*i+1]=(int32_t)(1073741824.*sin(2*AZ_PI*i/48));
    remaining=2;
    cJSON_Delete(report(0));assert(lease==2550&&!remaining);
    queued.sent_ms=clock_value-400;remaining=10;cJSON_Delete(report(0));
    assert(!az.rate);
    queued.sent_ms=clock_value;remaining=5;cJSON_Delete(report(1));
    for(unsigned k=0;k<8;k++){
        clock_value+=50;queued.sent_ms=clock_value;remaining=5;cJSON_Delete(report(1));
    }
    cJSON *j=report(1);
    assert(cJSON_GetArraySize(cJSON_GetObjectItem(j,"left"))==64);
    check_water(j);
    assert(cJSON_GetArraySize(cJSON_GetObjectItem(j,"trace"))==320);
    assert(cJSON_GetObjectItem(j,"buffer")->valueint==110);
    assert(fabs(cJSON_GetObjectItem(j,"lufs")->valuedouble+6)<.2);
    cJSON_Delete(j);
    for(int i=AZ_SPECTRUM;i<=AZ_SIGNAL;i++){
        char *json=az_view_report((enum az_view)i);assert(json);
        j=cJSON_Parse(json);free(json);assert(j);
        assert(!!cJSON_GetObjectItem(j,"water")== (i==AZ_SPECTRUM));
        assert(!!cJSON_GetObjectItem(j,"trace")== (i==AZ_STEREO));
        if(i==AZ_SIGNAL)assert(!cJSON_GetObjectItem(j,"buffer"));
        cJSON_Delete(j);
    }
    native.pcm4_open=1;native.lead_at=clock_value;native.lead_bytes=64;az_last.kbps=128;
    char *signal=az_view_report(AZ_SIGNAL);j=cJSON_Parse(signal);free(signal);
    assert(cJSON_IsTrue(cJSON_GetObjectItem(j,"pcm4")));
    assert(!strcmp(cJSON_GetObjectItem(j,"decoder")->valuestring,"software"));
    assert(cJSON_GetObjectItem(j,"leadBytes")->valueint==64);
    assert(fabs(cJSON_GetObjectItem(j,"buffer")->valuedouble-.004)<.00001);
    cJSON_Delete(j);
    native.lead_at=clock_value-1001;native.pcm4_stalled=1;
    signal=az_view_report(AZ_SIGNAL);j=cJSON_Parse(signal);free(signal);
    assert(!cJSON_GetObjectItem(j,"leadBytes")&&!cJSON_GetObjectItem(j,"buffer"));
    assert(cJSON_IsFalse(cJSON_GetObjectItem(j,"pcm4")));cJSON_Delete(j);
    assert(az_pressure(0,19000)==2&&az_pressure(2,30000)==2);
    assert(az_pressure(2,40000)==1&&az_pressure(1,45000)==1&&az_pressure(1,60000)==0);
    FILE *mem=tmpfile();assert(mem);
    fputs("MemFree: 23000 kB\nCached: 28000 kB\nShmem: 5000 kB\n",mem);
    rewind(mem);assert(az_available(mem)==40250);
    fseek(mem,0,SEEK_END);fputs("Inactive(file): 16000 kB\nDirty: 3000 kB\n",mem);rewind(mem);
    assert(az_available(mem)==29000);
    fseek(mem,0,SEEK_END);fputs("MemAvailable: 18000 kB\n",mem);rewind(mem);
    assert(az_available(mem)==18000);
    long swap_total=99,swap_used=99;rewind(mem);
    assert(az_memory(mem,&swap_total,&swap_used)==18000&&swap_total==-1&&swap_used==-1);
    fseek(mem,0,SEEK_END);fputs("SwapTotal: 16380 kB\nSwapFree: 12284 kB\n",mem);rewind(mem);
    assert(az_memory(mem,&swap_total,&swap_used)==18000&&swap_total==16380&&swap_used==4096);
    fseek(mem,0,SEEK_END);fputs("SwapFree: 16381 kB\n",mem);rewind(mem);
    assert(az_memory(mem,&swap_total,&swap_used)==18000&&swap_total==-1&&swap_used==-1);fclose(mem);
    char *health=az_health();assert(health&&strstr(health,"pressure"));free(health);
    az_dark=az_critical=false; /* Do not depend on the test host's spare RAM. */
    unsigned series=az_series;
    queued.seq+=4;remaining=1;j=report(0);
    assert(cJSON_IsTrue(cJSON_GetObjectItem(j,"gap")));cJSON_Delete(j);
    remaining=5;j=report(1);
    assert(az_series==series&&!cJSON_GetObjectItem(j,"lufs"));cJSON_Delete(j);
    /* The dark spectrum page keeps a bounded FFT window only. Other
     * clients cannot silently renew an expensive meter in the background. */
    az_dark=true;
    for(int i=0;i<2;i++){
        uint64_t before=lease;
        clock_value+=10;cJSON_Delete(report(0));assert(lease==before);
        char *lite=az_view_report(AZ_SPECTRUM);free(lite);
        clock_value+=125;queued.sent_ms=clock_value;remaining=12;
        lite=az_view_report(AZ_SPECTRUM);j=cJSON_Parse(lite);free(lite);assert(j);
        assert(cJSON_IsTrue(cJSON_GetObjectItem(j,"live"))&&az_series==series);
        check_water(j);
        /* Compare the same sample window, not a different phase of the tone. */
        struct az_meter full=az;az_fft(&full,0,0);az_fft(&full,1,0);
        assert(!memcmp(az.water,full.water,sizeof(az.water)));
        assert(!cJSON_GetObjectItem(j,"left")&&!cJSON_GetObjectItem(j,"trace"));
        assert(az.filled==AZ_N&&az.ticks==0&&az.sub==0&&az_until==clock_value+550);
        cJSON_Delete(j);az_dark=false;az_critical=true;
    }
    az_critical=false;
    cJSON_Delete(report(0));remaining=5;j=report(1);assert(az_series==series);
    check_water(j);
    assert(cJSON_GetArraySize(cJSON_GetObjectItem(j,"right"))==AZ_BANDS);
    assert(cJSON_GetArraySize(cJSON_GetObjectItem(j,"trace"))==AZ_TRACE*2);
    cJSON_Delete(j);
    queued.epoch++;remaining=5;j=report(1);
    assert(az_series!=series&&!cJSON_GetObjectItem(j,"lufs"));cJSON_Delete(j);
    series=az_series;
    native.paused=1;j=report(0);assert(!strcmp(cJSON_GetObjectItem(j,"reason")->valuestring,"paused"));cJSON_Delete(j);native.paused=0;
    native.paused=1;native.waiting=1;j=report(0);assert(!strcmp(cJSON_GetObjectItem(j,"reason")->valuestring,"paused"));cJSON_Delete(j);native.paused=native.waiting=0;
    native.buffering=1;j=report(0);assert(!strcmp(cJSON_GetObjectItem(j,"reason")->valuestring,"buffering"));cJSON_Delete(j);native.buffering=0;
    clock_value+=600;az_drain();assert(!az.rate&&!az_until);
    cJSON_Delete(report(0));
    queued.sent_ms=clock_value;remaining=5;cJSON_Delete(report(1));
    assert(az_series==series);
    az_generation++;az_drain();assert(!az.rate);cJSON_Delete(report(0));remaining=5;cJSON_Delete(report(1));assert(az_series!=series);
    test_pacing();
    native.active=0;cJSON_Delete(report(0));
    puts("Analyzer lease, packet age, FFT-only waterfall, pressure, seek, pause and decoder reset passed.");
    return 0;
}
