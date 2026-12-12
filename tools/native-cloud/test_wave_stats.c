/* SPDX-License-Identifier: MIT. Standalone fixture, no real device paths. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <time.h>
#include "cJSON.h"
#ifdef _WIN32
#define O_NOFOLLOW 0
#define O_CLOEXEC 0
#define O_NONBLOCK 0
#endif
#define NCACHE "."
enum { PB_SEEK=0 };
static struct {int active,player,paused,buffering,waiting;unsigned elapsed;struct {unsigned pending;} session;} native;
static uint64_t clock_ms;
static time_t wall=1797120000;
static time_t fake_time(time_t *out){if(out)*out=wall;return wall;}
static uint64_t now(void){return clock_ms;}
static cJSON *song;
static cJSON *native_song(void){return song;}
static const char *nstr(const cJSON*j,const char*k){const cJSON*v=cJSON_GetObjectItemCaseSensitive(j,k);return cJSON_IsString(v)?v->valuestring:"";}
static int nint(cJSON*j,const char*k){cJSON*v=cJSON_GetObjectItemCaseSensitive(j,k);return cJSON_IsNumber(v)?v->valueint:0;}
static int cache_open(const char *path){return open(path,O_RDONLY);}
#define time fake_time
#include "wave_stats.h"
#undef time
static void step(unsigned advance){clock_ms+=1000;native.elapsed+=advance;wave_tick();}
int main(void){
    assert(access(WAVE_PATH,F_OK)!=0&&access(WAVE_PATH ".part",F_OK)!=0);
    song=cJSON_Parse("{\"name\":\"月亮\",\"artist\":\"歌手\"}");
    native.active=1;native.player=123;step(0);step(1000);step(1000);
    step(90000);native.session.pending=1;step(1000);native.session.pending=0;step(1000);
    native.paused=1;step(1000);step(1000);assert(wave.weekly==2000&&wave.lifetime==2000);
    assert(access(WAVE_PATH,F_OK)==0);
    memset(&wave,0,sizeof(wave));
    char *text=wave_card();cJSON *stats=cJSON_Parse(text);free(text);
    assert(nint(stats,"seconds")==2&&nint(stats,"level")==1&&nint(stats,"days")==1);
    assert(!strcmp(nstr(stats,"artist"),"歌手")&&!strcmp(nstr(stats,"song"),"月亮"));
    cJSON_Delete(stats);wall+=7*86400;
    text=wave_card();stats=cJSON_Parse(text);free(text);
    assert(nint(stats,"days")==8&&!nint(stats,"seconds")&&!nstr(stats,"song")[0]);
    assert(wave.lifetime==2000);cJSON_Delete(stats);cJSON_Delete(song);
    assert(!unlink(WAVE_PATH));puts("Wave local progress, seek, pause, persistence and week boundary passed");
    return 0;
}
