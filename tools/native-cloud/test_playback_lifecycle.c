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
