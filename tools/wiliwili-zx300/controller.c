/* SPDX-License-Identifier: MIT. Fixed-action, loopback-only Sony UI supervisor. */
#define _GNU_SOURCE
#include <alsa/asoundlib.h>
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#define ROOT "/tmp/zx300-wiliwili"
#define RUNTIME "/tmp/wiliwili-runtime"
#define STORAGE "/contents/.wiliwili-zx300"
#define CONFIG "/data/wiliwili-zx300"
#include "audio-route.h"
#include "display-lease.h"
static struct zx_display_lease *display_lease;
static volatile sig_atomic_t stopping;
static pid_t child,network_child;
static int ipc=-1,keys=-1,power_keys=-1,exit_code,ready_fd=-1;
static bool prepared,ready,hold,key_down[KEY_MAX+1];
static uint64_t heartbeat,prepare_at,close_at,play_at;
static char token[65],message[96];
static uint64_t ms(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
static void stop_signal(int n){(void)n;stopping=1;}
static bool idle(void){bool found=false;for(int i=0;i<8;i++){char p[96],s[48];snprintf(p,sizeof(p),"/proc/asound/card0/pcm%dp/sub0/status",i);FILE*f=fopen(p,"r");if(!f)continue;found=true;bool ok=fgets(s,sizeof(s),f)&&!strcmp(s,"closed\n");fclose(f);if(!ok)return false;}return found;}
static int command(const char*a,const char*b,const char*c,const char*d){pid_t p=fork();if(!p){execl("/system/xbin/busybox","busybox",a,b,c,d,NULL);_exit(127);}if(p<0)return -1;int s;for(int i=0;i<50;i++){if(waitpid(p,&s,WNOHANG)==p)return WIFEXITED(s)?WEXITSTATUS(s):-1;usleep(20000);}kill(p,SIGKILL);waitpid(p,&s,0);return -1;}
static int keyboard(const char *wanted){for(int i=0;i<32;i++){char p[64],n[128]={0};snprintf(p,sizeof(p),"/dev/input/event%d",i);int f=open(p,O_RDONLY|O_NONBLOCK|O_CLOEXEC);if(f<0)continue;if(ioctl(f,EVIOCGNAME(sizeof(n)),n)>=0&&!strcmp(n,wanted))return f;close(f);}return -1;}
static void send_child(const char*s){if(ipc>=0)send(ipc,s,strlen(s),MSG_NOSIGNAL|MSG_DONTWAIT);}
#include "screen.h"
#include "diagnostics.h"
static void change_volume(int v){if(v<0)v=0;if(v>120)v=120;if(ctl&&control("master volume",v,NULL,false)>=0){volume=v;char s[40];snprintf(s,sizeof(s),"volume %d",volume);send_child(s);FILE*f=fopen(CONFIG "/volume.next","w");if(f){fprintf(f,"%d\n",volume);if(!fclose(f))rename(CONFIG "/volume.next",CONFIG "/volume");}}}
static void request_close(void){if(child&&!close_at){send_child("quit");close_at=ms();}}
static void finish(int status){zx_diag_log("supervisor",1,"player_exit pid=%d status=%d signal=%d",(int)child,status,WIFSIGNALED(status)?WTERMSIG(status):0);exit_code=WIFEXITED(status)?WEXITSTATUS(status):128+(WIFSIGNALED(status)?WTERMSIG(status):0);screen_set(false);child=0;ready=prepared=false;zx_display_set(display_lease,0);close_at=play_at=0;if(ipc>=0)close(ipc);ipc=-1;restore();if(keys>=0){ioctl(keys,EVIOCGRAB,0);close(keys);}keys=-1;if(power_keys>=0){ioctl(power_keys,EVIOCGRAB,0);close(power_keys);}power_keys=-1;power_down=false;last_power_edge=0;memset(key_down,0,sizeof(key_down));hold=false;command("umount",RUNTIME,NULL,NULL);unlink(ROOT "/active");printf("exit=%d audio restored\n",exit_code);}
#include "network.h"
#include "cache.h"
static bool start_app(void){
 zx_diag_log("supervisor",1,"prepare_start local=%d",local_video[0]!=0);
 if(child||!prepared||!idle())return false;
 if(!display_lease||display_lease->acknowledged!=display_lease->generation){snprintf(message,sizeof(message),"Sony display not isolated");prepared=false;zx_display_set(display_lease,0);return false;}
 mkdir(RUNTIME,0700);
 /* Bind mount flags affect only this view, never Sony's storage mount. */
 FILE*m=fopen("/proc/mounts","r");char line[1024];bool mounted=false;if(m){while(fgets(line,sizeof(line),m))if(strstr(line," " RUNTIME " "))mounted=true;fclose(m);}
 if(!mounted){pid_t p=fork();if(!p){execl("/system/xbin/busybox","busybox","mount","-o","bind",STORAGE,RUNTIME,NULL);_exit(127);}int s;if(p<0||waitpid(p,&s,0)!=p||!WIFEXITED(s)||WEXITSTATUS(s))return false;}
 if(command("mount","-o","remount,bind,ro,exec",RUNTIME))return false;
 keys=keyboard("icx_key");if(keys<0||ioctl(keys,EVIOCGRAB,1)<0){snprintf(message,sizeof(message),"keys busy");goto fail;}
 power_keys=keyboard("mtk-kpd");
 if(power_keys<0||ioctl(power_keys,EVIOCGRAB,1)<0){snprintf(message,sizeof(message),"power keys busy");goto fail;}
 power_down=false;last_power_edge=0;screen_locked=false;
 unsigned char bits[(KEY_MAX+8)/8]={0};ioctl(keys,EVIOCGKEY(sizeof(bits)),bits);for(unsigned i=0;i<=KEY_MAX;i++)key_down[i]=(bits[i/8]>>(i%8))&1;hold=key_down[35];send_child(hold?"hold on":"hold off");
 volume=24;FILE*f=fopen(CONFIG "/volume","r");if(f){int v;if(fscanf(f,"%d",&v)==1&&v>=0&&v<=120)volume=v;fclose(f);}
 if(route()<0){snprintf(message,sizeof(message),"audio route failed");goto fail;}
 int sockets[2];if(socketpair(AF_UNIX,SOCK_DGRAM|SOCK_CLOEXEC,0,sockets)){goto fail;}
 child=fork();if(!child){
  pid_t parent=getppid();prctl(PR_SET_PDEATHSIG,SIGTERM);if(getppid()!=parent)_exit(125);
  close(sockets[0]);int bridge=fcntl(sockets[1],F_DUPFD,64);if(bridge<0)_exit(125);close(sockets[1]);
  char b[32];snprintf(b,sizeof(b),"%d",bridge);setenv("ZX300_IPC_FD",b,1);snprintf(b,sizeof(b),"%d",volume);setenv("ZX300_VOLUME",b,1);
  setenv("XDG_CONFIG_HOME",CONFIG,1);setenv("SDL_VIDEODRIVER","offscreen",1);setenv("ZX300_FBDEV_WINDOW","1",1);
  setenv("SDL_VIDEO_GL_DRIVER","/system/lib/libMali_linux.so",1);setenv("SDL_VIDEO_EGL_DRIVER","/system/lib/libMali_linux.so",1);
  setenv("ALSA_CONFIG_PATH",RUNTIME "/alsa.conf",1);setenv("SSL_CERT_FILE",RUNTIME "/ca.pem",1);setenv("CURL_CA_BUNDLE",RUNTIME "/ca.pem",1);
  if(access(ROOT "/profile",F_OK)==0)setenv("ZX300_FRAME_PROFILE","1",1);else unsetenv("ZX300_FRAME_PROFILE");
  if(access(ROOT "/legacy-present",F_OK)==0)setenv("ZX300_LEGACY_PRESENT","1",1);else unsetenv("ZX300_LEGACY_PRESENT");
  if(access(ROOT "/legacy-cache",F_OK)==0)setenv("ZX300_LEGACY_CACHE","1",1);else unsetenv("ZX300_LEGACY_CACHE");
  if(local_video[0])setenv("ZX300_LOCAL_VIDEO",local_video,1);else unsetenv("ZX300_LOCAL_VIDEO");
  unsetenv("ZX300_SMOKE_FRAMES");unsetenv("ZX300_SMOKE_VIDEO");unsetenv("ZX300_SMOKE_HOME");
  FILE *test=local_video[0]?NULL:fopen(ROOT "/test-bvid","r");if(test){char bv[16]={0};if(fgets(bv,sizeof(bv),test)&&strlen(bv)==12&&bv[0]=='B'&&bv[1]=='V'&&strspn(bv,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")==12)setenv("ZX300_TEST_BVID",bv,1);fclose(test);}
  if(chdir(RUNTIME))_exit(125);int log=open(ROOT "/app.log",O_WRONLY|O_CREAT|O_TRUNC,0600);if(log>=0){dup2(log,1);dup2(log,2);close(log);}int null=open("/dev/null",O_RDONLY);if(null>=0){dup2(null,0);close(null);}
  execl(RUNTIME "/ld-linux-armhf.so.3","ld-linux-armhf.so.3","--library-path",RUNTIME "/lib:/system/lib",RUNTIME "/wiliwili",NULL);_exit(127);
 }
 close(sockets[1]);if(child<0){child=0;close(sockets[0]);goto fail;}ipc=sockets[0];fcntl(ipc,F_SETFL,O_NONBLOCK);heartbeat=ms();prepared=false;ready=false;close_at=0;exit_code=0;message[0]=0;
 f=fopen(ROOT "/active","w");if(f){fprintf(f,"%d\n",child);fclose(f);}return true;
fail:
 restore();if(keys>=0){ioctl(keys,EVIOCGRAB,0);close(keys);}keys=-1;if(power_keys>=0){ioctl(power_keys,EVIOCGRAB,0);close(power_keys);}power_keys=-1;screen_set(false);prepared=false;command("umount",RUNTIME,NULL,NULL);return false;
}
static void reply_all(int fd,const char*p,size_t n){uint64_t end=ms()+200;while(n&&ms()<end){ssize_t k=send(fd,p,n,MSG_NOSIGNAL);if(k>0){p+=k;n-=k;continue;}if(k<0&&(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR)){struct pollfd f={fd,POLLOUT,0};poll(&f,1,10);continue;}break;}}
static void http(int listener){
 int fd=accept4(listener,NULL,NULL,SOCK_CLOEXEC|SOCK_NONBLOCK);if(fd<0)return;
 char req[2048]={0};size_t n=0;uint64_t end=ms()+200;while(n<sizeof(req)-1&&ms()<end){struct pollfd p={fd,POLLIN,0};if(poll(&p,1,10)<=0)continue;ssize_t k=read(fd,req+n,sizeof(req)-1-n);if(k<=0)break;n+=k;req[n]=0;if(strstr(req,"\r\n\r\n"))break;}
 char method[8],path[128],prefix[70];snprintf(prefix,sizeof(prefix),"/%s/",token);int code=403;bool network_reply=false,cache_reply=false,diag_reply=false;
 if(sscanf(req,"%7s %127s",method,path)==2&&!strncmp(path,prefix,strlen(prefix))){const char*r=path+strlen(prefix);
  if(!strcmp(method,"GET")&&!strcmp(r,"status")){code=200;heartbeat=ms();}
  else if(!strcmp(method,"POST")&&!strcmp(r,"diagnostics/export")&&!child){code=diag_export()?200:500;diag_reply=true;}
  else if(!strcmp(method,"GET")&&!strcmp(r,"diagnostics")){code=200;diag_reply=true;}
  else if(!strcmp(method,"POST")&&(!strcmp(r,"diagnostics/on")||!strcmp(r,"diagnostics/off"))){mkdir(ZX_DIAG_DIR,0700);if(!strcmp(r,"diagnostics/on")){int df=open(ZX_DIAG_DIR "/verbose",O_CREAT|O_WRONLY|O_CLOEXEC,0600);code=df>=0?200:500;if(df>=0)close(df);}else code=unlink(ZX_DIAG_DIR "/verbose")==0||errno==ENOENT?200:500;diag_reply=true;zx_diag_log("supervisor",1,"verbose=%d",access(ZX_DIAG_DIR "/verbose",F_OK)==0);}
  else if(!strcmp(method,"GET")&&!strcmp(r,"cache")&&!child){code=200;cache_reply=true;}
  else if(!strcmp(method,"GET")&&!strcmp(r,"network")){code=200;network_reply=true;}
  else if(!strcmp(method,"POST")&&!strncmp(r,"network/",8)){
   const char*op=r+8;network_reply=true;
   if(!strncmp(op,"select/",7))code=net_start("select",op+7)?202:409;
   else code=net_start(op,"")?202:409;
  }
  else if(!strcmp(method,"POST")&&(!strcmp(r,"prepare")||!strncmp(r,"prepare-local/",14))){code=409;bool local=!strncmp(r,"prepare-local/",14);if(!child&&(local?cache_select(r+14):net_fresh())&&idle()&&access("/tmp/zx300-launch-session",F_OK)!=0&&access(STORAGE "/wiliwili",R_OK)==0){if(!local)local_video[0]=0;prepared=true;display_lease->generation++;display_lease->acknowledged=0;zx_display_set(display_lease,ms()+3000);prepare_at=ms();message[0]=0;code=202;}}
  else if(!strcmp(method,"POST")&&!strcmp(r,"start")){code=start_app()?202:409;}
  else if(!strcmp(method,"POST")&&!strcmp(r,"close")){prepared=false;request_close();code=202;}
 }
 char body[256],header[256];int len=snprintf(body,sizeof(body),"{\"running\":%s,\"prepared\":%s,\"ready\":%s,\"volume\":%d,\"exitCode\":%d,\"message\":\"%s\"}",child?"true":"false",prepared?"true":"false",ready?"true":"false",volume,exit_code,message);
 if(diag_reply)len=snprintf(body,sizeof(body),"{\"verbose\":%s}",access(ZX_DIAG_DIR "/verbose",F_OK)==0?"true":"false");
 char*net_body=cache_reply?cache_json():network_reply?net_json():NULL;const char*response=net_body?net_body:body;if(net_body)len=strlen(net_body);
 int h=snprintf(header,sizeof(header),"HTTP/1.1 %d Result\r\nContent-Type: application/json\r\nContent-Length: %d\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n",code,len);reply_all(fd,header,h);reply_all(fd,response,len);free(net_body);close(fd);
}
int main(void){
 char model[2048]={0};FILE*f=fopen("/proc/cmdline","r");if(!f)return 2;if(!fgets(model,sizeof(model),f)){fclose(f);return 2;}fclose(f);if(geteuid()||!strstr(model,"icx_pm_helper.icx_modelid=0x23000004 "))return 2;
 umask(077);mkdir(ROOT,0700);mkdir(CONFIG,0700);int lock=open(ROOT "/lock",O_RDWR|O_CREAT|O_CLOEXEC,0600);if(lock<0||flock(lock,LOCK_EX|LOCK_NB))return 0;
 int ack[2];if(pipe2(ack,O_CLOEXEC))return 2;pid_t daemon_pid=fork();if(daemon_pid<0)return 2;
 if(daemon_pid){close(ack[1]);struct pollfd p={ack[0],POLLIN,0};char ok=0;int valid=poll(&p,1,2000)>0&&read(ack[0],&ok,1)==1&&ok==1;close(ack[0]);return valid?0:2;}
 close(ack[0]);ready_fd=ack[1];if(setsid()<0||chdir("/"))return 2;int null=open("/dev/null",O_RDWR);if(null<0)return 2;dup2(null,0);dup2(null,1);dup2(null,2);if(null>2)close(null);
 signal(SIGHUP,SIG_IGN);signal(SIGPIPE,SIG_IGN);signal(SIGTERM,stop_signal);signal(SIGINT,stop_signal);
 f=fopen(ROOT "/pid","w");if(f){fprintf(f,"%d\n",getpid());fclose(f);}int log=open(ROOT "/controller.log",O_WRONLY|O_CREAT|O_TRUNC,0600);if(log>=0){dup2(log,1);dup2(log,2);close(log);}setvbuf(stdout,NULL,_IOLBF,0);
 unsigned char bytes[32];int rng=open("/dev/urandom",O_RDONLY|O_CLOEXEC);if(rng<0||read(rng,bytes,sizeof(bytes))!=sizeof(bytes))return 2;close(rng);for(int i=0;i<32;i++)snprintf(token+i*2,3,"%02x",bytes[i]);
 int server=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC,0);struct sockaddr_in a={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};socklen_t size=sizeof(a);if(server<0||bind(server,(struct sockaddr*)&a,size)||listen(server,4)||getsockname(server,(struct sockaddr*)&a,&size))return 2;
 f=fopen(ROOT "/endpoint","w");if(!f)return 2;fprintf(f,"%u %s\n",ntohs(a.sin_port),token);if(fclose(f))return 2;char ack_ready=1;if(write(ready_fd,&ack_ready,1)!=1)return 2;close(ready_fd);ready_fd=-1;
 display_lease=zx_display_map(true);if(!display_lease)return 2;
 diag_init();
 memset(display_lease,0,sizeof(*display_lease));display_lease->magic=ZX_DISPLAY_MAGIC;
 while(!stopping){if(child||prepared)zx_display_set(display_lease,ms()+3000);else zx_display_set(display_lease,0);struct pollfd p={server,POLLIN,0};if(poll(&p,1,20)>0)http(server);
  net_poll();diag_poll();
  if(child){int status;if(waitpid(child,&status,WNOHANG)==child){finish(status);continue;}
   char s[64];ssize_t n;while((n=recv(ipc,s,sizeof(s)-1,MSG_DONTWAIT))>0){s[n]=0;int v;if(!strcmp(s,"ready")){ready=true;send_child(hold?"hold on":"hold off");send_child(screen_locked?"screen off":"screen on");}else if(sscanf(s,"volume %d",&v)==1&&v>=0&&v<=120)change_volume(v);else if(!strcmp(s,"quit"))request_close();}
   struct input_event e;while(read(power_keys,&e,sizeof(e))==sizeof(e))if(e.type==EV_KEY&&e.code==KEY_POWER){zx_diag_log("supervisor",1,"wili_power value=%d",e.value);power_event(e.value,ms());}
   while(read(keys,&e,sizeof(e))==sizeof(e)){if(e.type!=EV_KEY||e.code>KEY_MAX)continue;bool was=key_down[e.code],press=e.value==1&&!was;key_down[e.code]=e.value!=0;if(e.code==35){hold=e.value!=0;send_child(hold?"hold on":"hold off");play_at=0;continue;}if(e.code==28&&!e.value)play_at=0;if(hold)continue;
    if(press||(e.value==2&&was)){if(e.code==115)change_volume(volume+1);if(e.code==114)change_volume(volume-1);}
    if(press){if(e.code==28){send_child("toggle");}if(e.code==105)send_child("up");if(e.code==106)send_child("down");}
   }
   if(ms()-heartbeat>4000&&!close_at){zx_diag_log("supervisor",1,"heartbeat_timeout age=%llu",(unsigned long long)(ms()-heartbeat));request_close();}if(close_at&&ms()-close_at>1500)kill(child,SIGTERM);if(close_at&&ms()-close_at>3000)kill(child,SIGKILL);
  }else if(prepared&&ms()-prepare_at>4000)prepared=false;
 }
 if(child){kill(child,SIGTERM);int status;for(int i=0;i<40;i++){if(waitpid(child,&status,WNOHANG)==child){finish(status);break;}usleep(50000);}if(child){kill(child,SIGKILL);waitpid(child,&status,0);finish(status);}}
 zx_diag_log("supervisor",1,"supervisor_stop");if(diag_power>=0)close(diag_power);
 zx_display_set(display_lease,0);
 unlink(ROOT "/endpoint");unlink(ROOT "/pid");return 0;
}
