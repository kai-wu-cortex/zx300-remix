/* Exercise the production wake lease logic without writing host power files. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
static struct {
 int player;
 bool waiting, output_resume, download_recovering;
 struct { int pid; } stream, prefetch;
} native;
static uint64_t tick;
static uint64_t now(void){return tick;}
static bool sony;
static bool native_bluetooth(void){return sony;}
static int renewals, releases, playback, attempts;
static bool accept=true;
static bool power_write(bool hold,const char *key){
 attempts++;
 if(!accept)return false;
 if(!strcmp(key,"zx300_pan_stream 5000000000")){assert(hold);renewals++;}
 else if(!strcmp(key,"zx300_pan_stream")){assert(!hold);releases++;}
 else {assert(!strcmp(key,hold?"zx300_cloud_playback 30000000000":"zx300_cloud_playback"));playback+=hold?1:-1;}
 return true;
}
#include "playback_power.h"
int main(void){
 native.player=1;native_wake(true);assert(playback==1&&!renewals); /* local */
 native.stream.pid=2;native_wake(true);assert(renewals==1);
 tick=999;native_wake(true);assert(renewals==1);
 tick=1000;native_wake(true);assert(renewals==2);
 native_wake(false);assert(releases==1&&!playback); /* pause */
 native.player=0;native.waiting=true;native_wake(true);assert(renewals==3);
 native.stream.pid=0;native_wake(true);assert(releases==2&&playback==1);
 native.prefetch.pid=3;native.player=1;native.waiting=false;
 native_wake(true);assert(renewals==4);
 sony=true;native_wake(true);assert(releases==3);
 sony=false;native.player=0;native.output_resume=true;native_wake(true);assert(renewals==4);
 native.output_resume=false;native.download_recovering=true;assert(native_playback_pending());
 native.player=1;accept=false;native_wake(true);assert(renewals==4);
 int count=attempts;
 for(int i=0;i<500;i++)native_wake(true);
 assert(attempts==count);
 accept=true;tick+=1000;native_wake(true);assert(renewals==5);
 native_wake(false);native_wake(false);assert(!playback&&releases==4);
 native_wake(true);accept=false;native_wake(false);
 assert(native_stream_wake&&native_playback_wake);
 tick+=5001;native_wake(false);assert(!native_stream_wake&&native_playback_wake);
 tick+=30000;native_wake(false);assert(!native_playback_wake);
 accept=true;native_wake(true);assert(native_playback_wake&&native_stream_wake);
 native_wake(false);
 puts("Local, streaming, pause, resume, prefetch, handoff, failed write, stop: PASS");
 return 0;
}
