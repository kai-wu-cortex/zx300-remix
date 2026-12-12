/* SPDX-License-Identifier: MIT. Virtual worker, foreground and clock. */
#define _GNU_SOURCE
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <fcntl.h>
#include <unistd.h>
#ifndef _WIN32
#include <sys/file.h>
#include <sys/wait.h>
#else
#define O_NOFOLLOW 0
#define O_CLOEXEC 0
#define LOCK_EX 2
#define flock(fd,flag) 0
#define WIFEXITED(status) ((status)>=0)
#define WEXITSTATUS(status) (status)
#define strtok_r strtok_s
static char *strsep(char **p,const char *sep){
    if(!*p)return NULL;
    char *start=*p,*at=strpbrk(start,sep);if(at)*at++=0;*p=at;return start;
}
#endif
#include "cJSON.h"
#define BASE "/virtual"
#define NROOT BASE
#define OFFLINE BASE
#define unlink(p) ((void)(p))
#define fork() 7
struct native_job {pid_t pid;char out[160],err[160];};
struct playback_lease {const char *acquire,*release;int ttl,interval;};
static struct {
    bool active,clearing,waiting,buffering,download_recovering,output_resume;
    struct native_job jobs[1],stream,prefetch;
} native;
static char verb[32],argument[64],reply[12288],err[128];
static int failures,cancelled,downloads;
static bool held;
static int now(void){return 100;}
static void playback_lease_update(struct playback_lease *l,bool on,int t){(void)t;(void)l;held=on;}
static const char *native_quality(void){return "default";}
static bool native_bluetooth(void){return false;}
static bool native_id(const char *id){size_t n=strlen(id);return n&&n<=18&&strspn(id,"0123456789")==n;}
static const char *nstr(cJSON *j,const char *key){return cJSON_GetStringValue(cJSON_GetObjectItem(j,key));}
static void native_remove_stream(char *p){*p=0;}
static void native_cancel(pid_t *pid){if(*pid)cancelled++;*pid=0;}
static void native_line(const char *p,char *v,size_t n){(void)p;snprintf(v,n,"connected");}
static void native_read(const char *p,char *v,size_t n){snprintf(v,n,"%s",strstr(p,".err")?err:reply);}
static pid_t native_spawn(const char *script,const char *cmd,const char *arg,const char *out,const char *error){
    (void)script;(void)out;(void)error;strcpy(verb,cmd);strcpy(argument,arg);return 9;
}
static int native_stream_progress(const char *p,unsigned *a,unsigned *b){(void)p;*a=*b=3;return 1;}
static int cache_open(const char *p){(void)p;return -1;}
static cJSON *cache_source_info(const char *p){(void)p;return NULL;}
static bool cache_directory(void){return false;}
static bool cache_commit_unlocked(int fd,cJSON *song,unsigned total){(void)fd;(void)song;(void)total;return false;}
static bool cache_ready(const char *id,char *key,size_t size){(void)key;(void)size;return !strcmp(id,"1");}
static pid_t native_poll_child(pid_t pid,int *s){
#ifdef _WIN32
    *s=failures;
#else
    *s=failures<<8;
#endif
    failures=0;return pid;
}
static bool native_start_stream(struct native_job *job,char *p,size_t n,const char *id,const char *slot){
    assert(!strcmp(slot,"batch"));downloads++;job->pid=8;snprintf(p,n,"%s",id);return true;
}
#include "cache_batch.h"
int main(void){
    native.active=true;
    assert(!batch_start("../a"));assert(batch_start("91234"));assert(!batch_start("5"));
    batch_tick();assert(held&&!strcmp(verb,"ui-playlist")&&!strcmp(argument,"91234:0"));
    strcpy(reply,"page\t0\t22\n");
    for(int i=1;i<=20;i++)snprintf(reply+strlen(reply),sizeof(reply)-strlen(reply),"%d\t301\tSong\tArtist\n",i);
    batch_tick();assert(batch.skipped==1&&batch.total==22);
    batch_tick();assert(batch.stage==CACHE_AUDIO&&downloads==1);
    native.stream.pid=33;batch_tick();assert(cancelled==1&&!batch.job.pid&&batch.at==1);
    native.stream.pid=0;batch_tick();assert(downloads==2&&batch.stage==CACHE_AUDIO);
    failures=1;strcpy(err,"unavailable");batch_tick();assert(batch.failed==1);
    for(int i=0;i<80&&batch.offset<20;i++)batch_tick();
    assert(batch.saved==18&&!strcmp(argument,"91234:20"));
    strcpy(reply,"page\t20\t22\n21\t250\tTrack\tArtist\n");
    for(int i=0;i<8&&batch.running;i++)batch_tick();
    assert(!batch.running&&!held&&!strcmp(batch.status,"done")&&batch.saved==19&&batch.failed==2);
    cJSON *state=cJSON_CreateObject();batch_state(state);assert(cJSON_GetObjectItem(state,"batch"));cJSON_Delete(state);
    assert(batch_start(""));batch_tick();assert(!strcmp(verb,"ui-favorites")&&!strcmp(argument,"0"));
    strcpy(reply,"page\t0\t1\n../1\t90\tbad\tid\n");batch_tick();assert(!batch.running&&!strcmp(batch.status,"list-error"));
    assert(batch_start(""));batch_tick();strcpy(reply,"page\t0\t1\n55\t1\tvalid\tid\n");batch_tick();
    batch_tick();assert(batch.stage==CACHE_PUBLISH);batch_stop();assert(batch.stopping);
    batch_tick();assert(!batch.running&&batch.saved==1&&!strcmp(batch.status,"cancelled"));
    assert(batch_start(""));batch_tick();batch_tick();failures=1;strcpy(err,"insufficient_cache_space");batch_tick();
    assert(!batch.running&&!strcmp(batch.status,"space")&&!held);
    puts("All-page batch, skip, preemption, partial failure, invalid IDs, stop and disk-full passed.");
    return 0;
}
