/* SPDX-License-Identifier: MIT. Drive production lifecycle and pipe logic
 * with a virtual clock, synthetic child status and counted descriptors. */
#include <assert.h>
#include <stdlib.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#include "cJSON.h"
#define KEY_MAX 767
#define BASE "/fake"
#define NCACHE "/fake/cache"
#include "playback_state.h"
#ifndef O_CLOEXEC
#define O_CLOEXEC 0
#endif
#ifndef F_SETFL
#define F_SETFL 1
#define F_GETFL 2
#define F_SETFD 3
#define O_NONBLOCK 4
#endif
#ifdef _WIN32
#define WIFEXITED(s) ((s)>=0)
#define WEXITSTATUS(s) (s)
#else
#include <sys/wait.h>
#endif

static uint64_t tick;
static unsigned descriptors, advances, reconnects;
static int fault, pipes, finished, worker_done, missing, tampered, sink_blocked;
static const char *incoming;
static bool pan, online;
static char command[128];
static uint64_t now(void){return tick;}
static const char *native_output(void){return pan?"pan-bluetooth":"balanced";}
static bool native_bluetooth(void){return false;}
static bool native_pan_owned(void){return pan;}
static bool native_pan_audio(void){return pan;}
static bool native_wireless_audio(void){return pan;}
static bool power_write(bool hold,const char *key){(void)hold;(void)key;return true;}
static void native_trace_tick(void){}
static void native_cancel_timeout(pid_t *p,int n){(void)n;*p=0;}
static void native_cancel(pid_t *p){*p=0;}
static void native_save_audio(const char *p,const cJSON *j,int n){(void)p;(void)j;(void)n;}
static void native_remove_stream(char *p){p[0]=0;}
static const char *native_error(const char *s){return s;}
static cJSON *native_song(void){return cJSON_GetArrayItem(native.queue,0);}
static int nint(cJSON *j,const char*k){cJSON *v=cJSON_GetObjectItem(j,k);return v?v->valueint:0;}
static const char *nstr(cJSON *j,const char*k){return cJSON_GetObjectItem(j,k)->valuestring;}
static void native_play(int n){assert(n==1);advances++;}
static void native_line(const char *path,char *dst,size_t n){
    const char *line=tampered?"/CloudMusic/stream-7-999.mp3":"/CloudMusic/stream-7-42.mp3";
    if(strstr(path,"audio-status"))line="ready";
    else if(strstr(path,"status"))line=online?"connected":"offline";
    snprintf(dst,n,"%s",line);
}
static void native_read(const char *p,char *out,size_t n){
    (void)p;snprintf(out,n,"download_retryable=1");
}
static bool native_start_stream(struct native_job *j,char *path,size_t n,const char *id,const char *slot){
    (void)id;(void)slot;snprintf(path,n,NCACHE "/stream-7-42.mp3");
    native.announced=false;j->pid=42;reconnects++;return true;
}
static int native_stream_progress(const char *p,unsigned *a,unsigned *b){
    (void)p;*a=worker_done==1?100000:65536;*b=100000;
    return missing?-2:(worker_done==1?1:0);
}
static pid_t native_poll_child(pid_t p,int *status){
    *status=0;
    if(p==42){if(worker_done==2)*status=257;return worker_done?p:0;}
    assert(p==43);return finished?p:0;
}
static int fake_pipe(int *pair){
    if(++pipes==fault)return -1;
    pair[0]=2*pipes+4;pair[1]=pair[0]+1;descriptors+=2;
    return 0;
}
static int fake_close(int fd){assert(fd>=6&&descriptors);descriptors--;return 0;}
static int fake_write(int fd,const void *data,size_t n){
    (void)fd;
    if(sink_blocked){errno=EAGAIN;return -1;}
    if(fault==4){errno=EPIPE;return -1;}
    assert(n<sizeof(command));memcpy(command,data,n);command[n]=0;return (int)n;
}
static int fake_read(int fd,void *data,size_t n){
    (void)fd;
    if(!incoming||!*incoming){errno=EAGAIN;return -1;}
    size_t count=strlen(incoming);if(count>n)count=n;
    memcpy(data,incoming,count);incoming+=count;return (int)count;
}
static int fake_stat(struct stat *st){st->st_mode=S_IFREG;st->st_size=100000;return 0;}
#define pipe2(p,flags) fake_pipe(p)
#define fork() (fault==5?-1:43)
#define fcntl(fd,...) ((void)(fd),fault==3?-1:0)
#define execl(path,name,file,vol,route,end) ((void)(route))
#define close fake_close
#define read fake_read
#define write fake_write
#define lstat(p,st) fake_stat(st)
#include "playback_power.h"
#include "decoder_transport.h"
#include "playback_recovery.h"
#include "playback_engine.h"

static void prepare(void){
    native_stop_audio();assert(!descriptors&&!native_playback_wake&&!native_stream_wake);
    tick+=100;finished=worker_done=missing=tampered=fault=pipes=sink_blocked=0;
    pan=false;online=true;incoming=NULL;
    native.active=native.waiting=true;
    native.elapsed=native.start_seek=42000;
    strcpy(native.stream_path,NCACHE "/stream-7-42.mp3");
    strcpy(native.stream.out,"current");native.stream.pid=42;
}
int main(void){
    native.queue=cJSON_Parse("[{\"id\":\"7\"},{\"id\":\"8\"}]");assert(native.queue);
    for(int i=1;i<=5;i++){
        prepare();fault=i;native_playback_tick();
        assert(!descriptors&&!native.player&&native.player_in==-1&&native.player_out==-1);
        assert(native_phase()==PB_FAILED&&!native_playback_wake);
    }
    prepare();tampered=1;worker_done=1;native_playback_tick();
    assert(!descriptors&&native_phase()==PB_FAILED);
    prepare();missing=1;native_playback_tick();assert(native_phase()==PB_STARTING);
    tick+=PB_START_TIMEOUT;native_playback_tick();
    assert(native_phase()==PB_RECOVERING&&native.start_seek==42000&&!native.stream.pid);
    tick+=2100;missing=0;native_playback_tick();
    assert(reconnects==1&&native.player==43&&descriptors==2);
    assert(!strcmp(command,"seek 42000\npause 0\n"));
    incoming="{\"pcmBufferMs\":240,\"pcmXruns\":2,\"pcmSuspends\":1,\"pcmLatency\":1}\n{\"elapsed\":44000}\n{\"end";native_playback_tick();
    assert(native.pcm_buffer_ms==240&&native.pcm_xruns==2&&native.pcm_suspends==1&&native.pcm_latency);
    assert(native.elapsed==44000);
    native_suspend_output();assert(!descriptors&&native.output_resume&&native_playback_wake);
    pan=true;native_playback_tick();assert(descriptors==2&&native.player==43);
    incoming="{\"elapsed\":45000}\n{\"transportError\":true}\n{\"ended\":true,\"error\":true}\n";
    finished=1;native_playback_tick();
    assert(!descriptors&&native_phase()==PB_SWITCHING&&native.start_seek==45000&&!advances);
    tick+=1001;finished=0;native_playback_tick();
    assert(!strcmp(command,"seek 45000\npause 0\n"));
    decoder_control(PB_VOLUME,51);sink_blocked=1;native_playback_tick();
    assert(native.session.pending);sink_blocked=0;native_playback_tick();
    assert(!strcmp(command,"volume 51\n"));
    incoming="{\"ended\":true,\"error\":true}\n";finished=1;native_playback_tick();
    assert(!advances&&native_phase()==PB_FAILED&&!descriptors);
    prepare();native_playback_tick();finished=1;native_playback_tick();
    assert(!advances&&native_phase()==PB_FAILED&&!descriptors);
    prepare();native_playback_tick();incoming="{\"elapsed\":88000}\n{\"ended\":true,\"error\":false}\n";
    finished=1;native_playback_tick();assert(advances==1&&!descriptors&&native.elapsed==88000);
    prepare();native_playback_tick();worker_done=2;native_playback_tick();
    assert(native_phase()==PB_RECOVERING&&!descriptors&&!native.stream.pid);
    online=false;tick+=180001;native_playback_tick();assert(native_phase()==PB_FAILED&&!native_playback_wake);
    prepare();native_playback_tick();tick+=PB_OUTPUT_TIMEOUT;native_playback_tick();
    assert(native_phase()==PB_FAILED&&!descriptors&&native.start_seek==42000);
    prepare();native_playback_tick();native.pipe_error_at=1;native_suspend_output();
    assert(!native.pipe_error_at);
    prepare();native_playback_tick();decoder_control(PB_PAUSE,1);native.paused=true;
    sink_blocked=1;native_playback_tick();assert(native_playback_wake);
    sink_blocked=0;native_playback_tick();assert(!native_playback_wake&&!native_stream_wake);
    prepare();native_playback_tick();native_suspend_output();
    native.jobs[0].pid=45;tick+=60001;native_playback_tick();
    assert(!native.output_resume&&!native_playback_wake&&native_phase()==PB_FAILED);
    native.jobs[0].pid=0;
    for(int i=0;i<10000;i++){
        prepare();native_playback_tick();assert(descriptors==2);
        native_suspend_output();assert(!descriptors&&native.output_resume);
    }
    native_stop_audio();assert(!strcmp(native_phase_name(),"idle")&&!descriptors);
    cJSON_Delete(native.queue);
    puts("PASS: allocation failures, malformed path, retry, handoff, EOF race, deadlines, 10000 switches");
    return 0;
}
