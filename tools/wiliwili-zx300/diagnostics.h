/* SPDX-License-Identifier: MIT. Persistent boot and Sony power observations. */
#include "trace.h"
static int diag_power=-1,diag_sony=-1;
static uint64_t diag_next;
static bool diag_export(void) {
 const char*names[]={"boot-id","supervisor.log","supervisor.previous.log","app.log","app.previous.log","touch.log","touch.previous.log","gesture.log","gesture.previous.log","crash.txt","crash.previous.txt","app-maps.txt"};
 const char*dst="/contents/WILIWILI_LOGS";if(mkdir(dst,0700)&&errno!=EEXIST)return false;
 for(unsigned i=0;i<sizeof(names)/sizeof(names[0]);++i){
  char src[256],out[256];snprintf(src,sizeof(src),ZX_DIAG_DIR "/%s",names[i]);snprintf(out,sizeof(out),"%s/%s",dst,names[i]);
  int in=open(src,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);if(in<0)continue;
  int to=open(out,O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC|O_NOFOLLOW,0600);if(to<0){close(in);return false;}
  size_t total=0;char b[4096];ssize_t n;bool ok=true;
  while(total<1048576&&(n=read(in,b,sizeof(b)))>0){size_t done=0;while(done<(size_t)n){ssize_t w=write(to,b+done,n-done);if(w<=0){ok=false;break;}done+=w;}if(!ok)break;total+=n;}
  fsync(to);close(to);close(in);if(!ok)return false;
 }return true;
}
static int diag_find_sony(void) {
 DIR*d=opendir("/proc");if(!d)return 0;struct dirent*e;int pid=0;
 while((e=readdir(d))){char*end;long n=strtol(e->d_name,&end,10);if(*end||n<2)continue;
  char path[80],name[64];snprintf(path,sizeof(path),"/proc/%ld/comm",n);FILE*f=fopen(path,"r");if(!f)continue;
  if(fgets(name,sizeof(name),f)&&!strncmp(name,"HgrmMediaPlayer",15))pid=n;fclose(f);if(pid)break;
 }closedir(d);return pid;
}
static void diag_init(void) {
 char boot[80]={0},previous[80]={0};mkdir(ZX_DIAG_DIR,0700);
 FILE*f=fopen("/proc/sys/kernel/random/boot_id","r");if(f){if(!fgets(boot,sizeof(boot),f))boot[0]=0;fclose(f);}boot[strcspn(boot,"\r\n")]=0;
 f=fopen(ZX_DIAG_DIR "/boot-id","r");if(f){if(!fgets(previous,sizeof(previous),f))previous[0]=0;fclose(f);}
 zx_diag_log("supervisor",1,"start boot=%s previous_boot=%s",boot,previous);
 f=fopen(ZX_DIAG_DIR "/boot-id","w");if(f){fputs(boot,f);fflush(f);fsync(fileno(f));fclose(f);}
 diag_power=keyboard("mtk-kpd"); /* Observe only: never grab Sony's power input. */
}
static void diag_poll(void) {
 struct input_event e;if(diag_power>=0)while(read(diag_power,&e,sizeof(e))==sizeof(e))
  if(e.type==EV_KEY&&e.code==KEY_POWER)zx_diag_log("supervisor",1,"sony_power value=%d player=%d brightness=%d",e.value,(int)child,screen_read());
 uint64_t n=ms();if(n<diag_next)return;diag_next=n+2000;
 int sony=diag_find_sony();if(sony!=diag_sony){zx_diag_log("supervisor",1,"sony_pid old=%d new=%d player=%d",diag_sony,sony,(int)child);diag_sony=sony;}
 zx_diag_log("supervisor",0,"state sony=%d player=%d ready=%d screen_locked=%d brightness=%d heartbeat_age=%llu",sony,(int)child,ready,screen_locked,screen_read(),(unsigned long long)(n-heartbeat));
}
