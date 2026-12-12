/* Regression: losing UI polling must not kill an owned decoder. Kernel power
 * writes are redirected to private files; no real audio or system state changes. */
#define _GNU_SOURCE
#ifdef NDEBUG
#error "Playback regression requires assertions; compile with -UNDEBUG"
#endif
#include <stdarg.h>
#include <fcntl.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static char power_root[]="/tmp/zx300-lifecycle-XXXXXX";
static char test_trace[128];
#define STREAM_TRACE_FILE test_trace
static int test_open(const char *path,int flags,...){
 mode_t mode=0;if(flags&O_CREAT){va_list args;va_start(args,flags);mode=va_arg(args,int);va_end(args);}
 char file[128];
 if(!strcmp(path,"/sys/power/wake_lock")||!strcmp(path,"/sys/power/wake_unlock")){
  snprintf(file,sizeof(file),"%s/%s",power_root,strrchr(path,'/')+1);path=file;flags|=O_CREAT|O_TRUNC;mode=0600;
 }
 return open(path,flags,mode);
}
#define open test_open
#define main unused_service_suite
#include "test_service.c"
#undef main
#undef open
int main(int argc,char **argv){
 assert(argc==2&&mkdtemp(power_root));
 native.active=true;native.heartbeat=now();
 pid_t child=fork();assert(child>=0);
 if(!child){sleep(3);_exit(0);} /* Bounded even when a failing assertion aborts. */
 native.player=child;
 snprintf(test_trace,sizeof(test_trace),"%s/trace",power_root);
 native_trace_tick();assert(access(test_trace,F_OK)<0);
 int trace=open(test_trace,O_CREAT|O_WRONLY,0600);assert(trace>=0);close(trace);
 native_trace_after=0;native.elapsed=42000;native.received=65536;native.buffering=true;
 native_trace_tick();native_trace_tick();
 FILE*log=fopen(test_trace,"r");char line[512];assert(log&&fgets(line,sizeof(line),log));
 assert(strstr(line," 42000 65536 1 ")&&!fgets(line,sizeof(line),log));fclose(log);
 assert(!unlink(test_trace));native.buffering=false;native.elapsed=native.received=0;
 if(!strcmp(argv[1],"lease")){
  native.heartbeat=now()-21000;native_tick();
  assert(native.active&&native.player==child&&kill(child,0)==0);
  native.paused=true;native_tick();assert(native.active&&native.player==child);
  native_close();assert(!native.active&&!native.player);
  native.active=true;native_tick();assert(!native.active); /* stale idle UI still expires */
 }else{
  assert(!native_wireless_audio());native_tick();assert(native_playback_wake);
  native.paused=true;native_tick();assert(!native_playback_wake);
  native.paused=false;native_tick();assert(native_playback_wake);
  native_close();assert(!native_playback_wake&&!native.player);
 }
 char file[128];snprintf(file,sizeof(file),"%s/wake_lock",power_root);unlink(file);
 snprintf(file,sizeof(file),"%s/wake_unlock",power_root);unlink(file);assert(!rmdir(power_root));
 puts("Playback lifecycle regression passed");return 0;
}
