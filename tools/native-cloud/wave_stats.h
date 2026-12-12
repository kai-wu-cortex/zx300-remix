/* SPDX-License-Identifier: MIT
 * Device-local listening time. Never stores account identity or playback URLs.
 * A short progress sample is accepted only while the decoder is advancing. */
#ifndef ZX_WAVE_STATS_H
#define ZX_WAVE_STATS_H
#include <time.h>
#define WAVE_PATH NCACHE "/wave-listening.json"
enum { WAVE_LIMIT=128, WAVE_LABEL=128 };
struct wave_rank { char label[WAVE_LABEL]; unsigned ms; };
static struct {
    struct wave_rank artists[WAVE_LIMIT],songs[WAVE_LIMIT];
    int week,first;
    unsigned weekly,position;
    uint64_t lifetime,dirty,checked,previous;
    pid_t pid;
    bool loaded;
} wave;

static int wave_day(time_t wall){
    /* Match the Chinese UI calendar, with Monday at the start of the week. */
    return wall>=1609459200?(int)(((int64_t)wall+28800)/86400):0;
}
static void wave_add(struct wave_rank *rows,const char *label,unsigned ms){
    if(!label||!*label||!ms)return;
    size_t n=strlen(label);
    if(n>=WAVE_LABEL){
        n=WAVE_LABEL-1;
        while(n&&((unsigned char)label[n]&192)==128)n--;
    }
    if(!n)return;
    unsigned slot=0;
    for(unsigned i=0;i<WAVE_LIMIT;i++){
        if(!rows[i].ms){slot=i;break;}
        if(strlen(rows[i].label)==n&&!memcmp(rows[i].label,label,n)){
            if(ms<=604800000u-rows[i].ms)rows[i].ms+=ms;
            return;
        }
        if(rows[i].ms<rows[slot].ms)slot=i;
    }
    memcpy(rows[slot].label,label,n);rows[slot].label[n]=0;rows[slot].ms=ms;
}
static const char *wave_top(struct wave_rank *rows){
    unsigned slot=0;
    for(unsigned i=1;i<WAVE_LIMIT;i++)if(rows[i].ms>rows[slot].ms)slot=i;
    return rows[slot].label;
}
static void wave_read_rank(struct wave_rank *rows,const cJSON *list){
    if(!cJSON_IsArray(list))return;
    unsigned n=0;cJSON *item;
    cJSON_ArrayForEach(item,list){
        if(++n>WAVE_LIMIT)break;
        int ms=nint(item,"ms");
        if(ms>0&&ms<=604800000)wave_add(rows,nstr(item,"label"),(unsigned)ms);
    }
}
static void wave_load(int day){
    if(!day)return;
    if(!wave.loaded){
        wave.loaded=true;
        int fd=cache_open(WAVE_PATH);
        if(fd>=0){
            struct stat st;
            if(!fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_size>0&&st.st_size<=98304){
                size_t n=(size_t)st.st_size;char *s=malloc(n+1);
                if(s&&read(fd,s,n)==(ssize_t)n){
                    s[n]=0;cJSON *j=cJSON_ParseWithOpts(s,NULL,1);
                    const cJSON *total=cJSON_GetObjectItemCaseSensitive(j,"total");
                    int first=nint(j,"first"),ms=nint(j,"weekMs");
                    if(first>0&&first<=day&&cJSON_IsNumber(total)&&total->valuedouble>=0&&
                       total->valuedouble<1e13&&ms>=0&&ms<=604800000){
                        wave.first=first;wave.lifetime=(uint64_t)total->valuedouble;
                        wave.week=nint(j,"week");wave.weekly=(unsigned)ms;
                        wave_read_rank(wave.artists,cJSON_GetObjectItemCaseSensitive(j,"artists"));
                        wave_read_rank(wave.songs,cJSON_GetObjectItemCaseSensitive(j,"songs"));
                    }
                    cJSON_Delete(j);
                }
                free(s);
            }
            close(fd);
        }
    }
    int week=(day+3)/7;
    if(wave.week!=week){
        wave.week=week;wave.weekly=0;
        memset(wave.artists,0,sizeof(wave.artists));memset(wave.songs,0,sizeof(wave.songs));
    }
}
static bool wave_store_rank(cJSON *j,const char *key,struct wave_rank *rows){
    cJSON *a=cJSON_AddArrayToObject(j,key);if(!a)return false;
    for(unsigned i=0;i<WAVE_LIMIT&&rows[i].ms;i++){
        cJSON *o=cJSON_CreateObject();
        if(!o||!cJSON_AddItemToArray(a,o)){cJSON_Delete(o);return false;}
        if(!cJSON_AddStringToObject(o,"label",rows[i].label)||!cJSON_AddNumberToObject(o,"ms",rows[i].ms))return false;
    }
    return true;
}
static void wave_save(void){
    cJSON *j=cJSON_CreateObject();if(!j)return;
    bool ok=cJSON_AddNumberToObject(j,"first",wave.first)&&cJSON_AddNumberToObject(j,"total",(double)wave.lifetime)&&
        cJSON_AddNumberToObject(j,"week",wave.week)&&cJSON_AddNumberToObject(j,"weekMs",wave.weekly)&&
        wave_store_rank(j,"artists",wave.artists)&&wave_store_rank(j,"songs",wave.songs);
    char *s=ok?cJSON_PrintUnformatted(j):NULL;cJSON_Delete(j);if(!s)return;
    /* Best effort checkpoint. Avoid a blocking fsync on the audio control loop. */
    size_t n=strlen(s);
    int fd=open(WAVE_PATH ".part",O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK,0600);
    if(fd>=0){
        ok=n<=98304&&write(fd,s,n)==(ssize_t)n;
        if(close(fd))ok=false;
        if(ok&&!rename(WAVE_PATH ".part",WAVE_PATH))wave.dirty=0;
        else unlink(WAVE_PATH ".part");
    }
    free(s);
}
static void wave_tick(void){
    uint64_t t=now();
    if(t-wave.checked<500)return;
    wave.checked=t;
    bool audible=native.active&&native.player>0&&!native.paused&&!native.buffering&&!native.waiting&&
                 !(native.session.pending&(1u<<PB_SEEK));
    if(!audible&&!wave.pid&&!wave.dirty)return;
    int day=wave_day(time(NULL));
    if(audible&&day){
        wave_load(day);
        unsigned delta=native.elapsed-wave.position;
        uint64_t span=t-wave.previous;
        if(wave.pid==native.player&&span<=4000&&delta&&delta<=span+500){
            const cJSON *song=native_song();
            if(song){
                if(!wave.first)wave.first=day;
                wave.weekly+=delta;wave.lifetime+=delta;
                wave_add(wave.artists,nstr(song,"artist"),delta);
                wave_add(wave.songs,nstr(song,"name"),delta);
                if(!wave.dirty)wave.dirty=t;
            }
        }
        wave.pid=native.player;wave.position=native.elapsed;wave.previous=t;
    }else wave.pid=0;
    if(wave.dirty&&((!audible&&t-wave.dirty>1000)||t-wave.dirty>=60000)){
        wave_save();
        if(wave.dirty)wave.dirty=t;
    }
}
static char *wave_card(void){
    int day=wave_day(time(NULL));if(!day)return strdup("{}");
    wave_load(day);
    cJSON *j=cJSON_CreateObject();if(!j)return NULL;
    if(wave.first){
        cJSON_AddNumberToObject(j,"days",day-wave.first+1);
        cJSON_AddNumberToObject(j,"level",1+(double)(wave.lifetime/3600000));
        cJSON_AddNumberToObject(j,"seconds",wave.weekly/1000);
        cJSON_AddStringToObject(j,"artist",wave_top(wave.artists));
        cJSON_AddStringToObject(j,"song",wave_top(wave.songs));
    }
    char *s=cJSON_PrintUnformatted(j);cJSON_Delete(j);return s;
}
#endif
