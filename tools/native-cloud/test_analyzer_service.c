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
    int active,player,paused,buffering,waiting,offline,total,received,elapsed;
    struct {unsigned pending;} session;
} native;
static unsigned az_generation;
static int az_fd=5;
static uint64_t clock_value=2000,lease;
static struct az_packet queued;
static unsigned remaining;
static uint64_t now(void){return clock_value;}
static int native_wireless_audio(void){return 0;}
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
static cJSON *report(int live){
    char *s=az_report();assert(s);cJSON *j=cJSON_Parse(s);free(s);assert(j);
    assert(cJSON_IsTrue(cJSON_GetObjectItem(j,"live"))==live);
    return j;
}
int main(void){
    native.active=native.player=1;native.total=100;native.received=50;native.elapsed=10000;
    queued.frames=480;queued.rate=48000;queued.channels=2;queued.bits=24;queued.flac=1;
    for(unsigned i=0;i<480;i++)
        queued.data[2*i]=queued.data[2*i+1]=(int32_t)(1073741824.*sin(2*AZ_PI*i/48));
    remaining=2;
    cJSON_Delete(report(0));assert(lease==2550&&!remaining);
    queued.sent_ms=clock_value-400;remaining=10;cJSON_Delete(report(0));
    assert(!az.rate);
    queued.sent_ms=clock_value;remaining=40;cJSON *j=report(1);
    assert(cJSON_GetArraySize(cJSON_GetObjectItem(j,"left"))==64);
    assert(cJSON_GetArraySize(cJSON_GetObjectItem(j,"water"))==218);
    assert(cJSON_GetArraySize(cJSON_GetObjectItem(j,"trace"))==320);
    assert(cJSON_GetObjectItem(j,"buffer")->valueint==110);
    assert(fabs(cJSON_GetObjectItem(j,"lufs")->valuedouble+6)<.2);
    cJSON_Delete(j);
    for(int i=AZ_SPECTRUM;i<=AZ_SIGNAL;i++){
        char *json=az_view_report((enum az_view)i);assert(json);
        j=cJSON_Parse(json);free(json);assert(j);
        assert(!!cJSON_GetObjectItem(j,"water")== (i==AZ_SPECTRUM));
        assert(!!cJSON_GetObjectItem(j,"trace")== (i==AZ_STEREO));
        cJSON_Delete(j);
    }
    assert(az_pressure(0,19000)==2&&az_pressure(2,30000)==2);
    assert(az_pressure(2,40000)==1&&az_pressure(1,45000)==1&&az_pressure(1,60000)==0);
    FILE *mem=tmpfile();assert(mem);
    fputs("MemFree: 23000 kB\nCached: 28000 kB\nShmem: 5000 kB\n",mem);
    rewind(mem);assert(az_available(mem)==40250);
    fseek(mem,0,SEEK_END);fputs("Inactive(file): 16000 kB\nDirty: 3000 kB\n",mem);rewind(mem);
    assert(az_available(mem)==29000);
    fseek(mem,0,SEEK_END);fputs("MemAvailable: 18000 kB\n",mem);rewind(mem);
    assert(az_available(mem)==18000);fclose(mem);
    char *health=az_health();assert(health&&strstr(health,"pressure"));free(health);
    unsigned series=az_series;
    queued.seq+=4;remaining=1;j=report(0);
    assert(cJSON_IsTrue(cJSON_GetObjectItem(j,"gap")));cJSON_Delete(j);
    remaining=5;j=report(1);
    assert(az_series==series&&!cJSON_GetObjectItem(j,"lufs"));cJSON_Delete(j);
    az_dark=true;az_drain();assert(!az.rate&&!az_until);cJSON_Delete(report(0));assert(!az_until);
    az_dark=false;cJSON_Delete(report(0));remaining=5;cJSON_Delete(report(1));assert(az_series==series);
    queued.epoch++;remaining=5;j=report(1);
    assert(az_series!=series&&!cJSON_GetObjectItem(j,"lufs"));cJSON_Delete(j);
    series=az_series;
    native.paused=1;cJSON_Delete(report(0));native.paused=0;
    clock_value+=600;az_drain();assert(!az.rate&&!az_until);
    cJSON_Delete(report(0));
    queued.sent_ms=clock_value;remaining=5;cJSON_Delete(report(1));
    assert(az_series==series);
    az_generation++;az_drain();assert(!az.rate);cJSON_Delete(report(0));remaining=5;cJSON_Delete(report(1));assert(az_series!=series);
    native.active=0;cJSON_Delete(report(0));
    puts("Analyzer lease, packet age, JSON levels, seek, pause and decoder reset passed.");
    return 0;
}
