/* SPDX-License-Identifier: MIT
 * Independent progressive MP3 player. No Rockbox runtime or framebuffer.
 * stdin: pause 0|1, seek MS, volume 0..120, stop. stdout: bounded JSON state.
 */
#define _GNU_SOURCE
#include <alsa/asoundlib.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "quality.h"
#include "pcm_lowpower.h"
#include "pcm_idle_restore.h"
#include "pcm4_mode_lease.h"
#define OFFLINE "/contents/.astrapod-zx300/cloud/offline"
#define NETEASE_MUSIC_ROOT "/contents/MUSIC"
#include "music_library.h"
#define MINIMP3_IMPLEMENTATION
#define MINIMP3_ONLY_MP3
#include "vendor/minimp3.h"
#include "mp3_seek.h"
#ifdef ZX300_RUST_LITE
#include "stock_codec.h"
static bool stock_codec;
#endif
#include "stream_ranges.h"
static volatile sig_atomic_t stopping;
static void stop(int sig){(void)sig;stopping=1;}
static uint64_t clock_ms(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
#define ZX_ANALYZER_PLAYER
#include "analyzer_link.h"
#include "sony_bt_pcm.h"
#include "pan_bt_pcm.h"
static bool bluetooth,pan_bluetooth,balanced;
static snd_ctl_t *ctl;
static snd_pcm_t *pcm;
static struct saved {const char *name;snd_ctl_elem_value_t *value;} saved[]={
 {"master volume",NULL},{"master gain",NULL},{"analog playback mute",NULL},
 {"analog input device",NULL},{"output device",NULL},{"headphone amp",NULL},
 {"playback mute",NULL},{"digital playback mute",NULL},{"headphone mute",NULL}};
static int volume;
static bool mixer_snapshot,mixer_error;
static struct pcm4_mode_lease lp_mode;
static unsigned lp_generation;
static uint64_t jack_due;
static int jack_kind;
static bool jack_changed;
static int mixer_enum(const char *name){
 snd_ctl_elem_value_t *value;snd_ctl_elem_value_alloca(&value);
 snd_ctl_elem_value_set_interface(value,SND_CTL_ELEM_IFACE_MIXER);
 snd_ctl_elem_value_set_name(value,name);
 if(!ctl||snd_ctl_elem_read(ctl,value)<0)return -1;
 return (int)snd_ctl_elem_value_get_enumerated(value,0);
}
static bool other_ports_free(void){
 for(unsigned i=0;i<6;i++){
  if(i==4)continue;
  char path[64],state[16];
  snprintf(path,sizeof(path),"/proc/asound/card0/pcm%up/sub0/status",i);
  if(!lp_idle_load(path,state,sizeof(state))||strcmp(state,"closed\n"))return false;
 }
 return true;
}
static int selected_jack(void){
 int se=mixer_enum("jack status se"),btl=mixer_enum("jack status btl");
 return output_jack_ok(balanced,se,btl)?(balanced?btl:se):0;
}
static bool jack_current(void){
 return jack_kind&&selected_jack()==jack_kind&&
        mixer_enum("output device")==1&&mixer_enum("headphone amp")==(balanced?2:1);
}
static int jack_lost(void){
 jack_changed=true;
 puts("{\"jackLost\":true}");
 return -1;
}
static long mixer_value(const snd_ctl_elem_value_t *v,snd_ctl_elem_type_t type){
 if(type==SND_CTL_ELEM_TYPE_ENUMERATED)return snd_ctl_elem_value_get_enumerated(v,0);
 if(type==SND_CTL_ELEM_TYPE_BOOLEAN)return snd_ctl_elem_value_get_boolean(v,0);
 return snd_ctl_elem_value_get_integer(v,0);
}
static int control(const char *name,long value,const char *item,bool maximum){
 snd_ctl_elem_info_t *info;snd_ctl_elem_info_alloca(&info);
 snd_ctl_elem_info_set_interface(info,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_info_set_name(info,name);
 if(snd_ctl_elem_info(ctl,info)<0)return -1;
 snd_ctl_elem_type_t type=snd_ctl_elem_info_get_type(info);unsigned count=snd_ctl_elem_info_get_count(info);
 if(count!=1)return -1;
 if(item){
  if(type!=SND_CTL_ELEM_TYPE_ENUMERATED)return -1;
  unsigned n=snd_ctl_elem_info_get_items(info),i;
  for(i=0;i<n;i++){snd_ctl_elem_info_set_item(info,i);if(snd_ctl_elem_info(ctl,info)<0)return -1;if(!strcmp(item,snd_ctl_elem_info_get_item_name(info)))break;}
  if(i==n)return -1;value=i;
 }else if(type==SND_CTL_ELEM_TYPE_INTEGER){
  long lo=snd_ctl_elem_info_get_min(info),hi=snd_ctl_elem_info_get_max(info);
  if(maximum)value=hi;if(value<lo||value>hi)return -1;
 }else if(type!=SND_CTL_ELEM_TYPE_BOOLEAN)return -1;
 snd_ctl_elem_value_t *v;snd_ctl_elem_value_alloca(&v);snd_ctl_elem_value_set_interface(v,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_value_set_name(v,name);
 if(type==SND_CTL_ELEM_TYPE_ENUMERATED)snd_ctl_elem_value_set_enumerated(v,0,value);
 else if(type==SND_CTL_ELEM_TYPE_BOOLEAN)snd_ctl_elem_value_set_boolean(v,0,value);
 else snd_ctl_elem_value_set_integer(v,0,value);
 if(snd_ctl_elem_write(ctl,v)<0||snd_ctl_elem_read(ctl,v)<0)return -1;
 long actual=mixer_value(v,type);
 if(actual!=value){fprintf(stderr,"mixer_readback_failed=%s\n",name);return -1;}
 return 0;
}
static void player_volume(int level){
 if(ctl&&!jack_current()){jack_lost();mixer_error=true;stopping=1;return;}
 if(ctl&&control("master volume",level,NULL,false)<0){
  mixer_error=true;stopping=1;
 }else volume=level;
}
static bool jack_wait(unsigned milliseconds){
 return !stopping&&usleep(milliseconds*1000)==0&&!stopping;
}
static int route(void){
 if(snd_ctl_open(&ctl,"hw:0",0)<0)return -1;
 jack_kind=output_stable_jack(selected_jack,jack_wait);
 if(stopping)return -1;
 if(!jack_kind)return jack_lost();
 for(unsigned i=0;i<sizeof(saved)/sizeof(saved[0]);i++){
  if(snd_ctl_elem_value_malloc(&saved[i].value)<0)return -1;
  snd_ctl_elem_value_set_interface(saved[i].value,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_value_set_name(saved[i].value,saved[i].name);
  if(snd_ctl_elem_read(ctl,saved[i].value)<0){snd_ctl_elem_value_free(saved[i].value);saved[i].value=NULL;if(i>=7)continue;fprintf(stderr,"missing mixer: %s\n",saved[i].name);return -1;}
 }
 if(stopping||!other_ports_free())return -1;
 if(selected_jack()!=jack_kind)return jack_lost();
 mixer_snapshot=true;
 return output_stage(balanced,saved[7].value!=NULL,saved[8].value!=NULL,control);
}
static int restore_control(unsigned row){
 if(!saved[row].value)return 0;
 snd_ctl_elem_info_t *info;snd_ctl_elem_info_alloca(&info);
 snd_ctl_elem_info_set_interface(info,SND_CTL_ELEM_IFACE_MIXER);
 snd_ctl_elem_info_set_name(info,saved[row].name);
 if(snd_ctl_elem_info(ctl,info)<0||snd_ctl_elem_info_get_count(info)!=1)return -1;
 snd_ctl_elem_type_t type=snd_ctl_elem_info_get_type(info);
 if(type!=SND_CTL_ELEM_TYPE_ENUMERATED&&type!=SND_CTL_ELEM_TYPE_INTEGER&&type!=SND_CTL_ELEM_TYPE_BOOLEAN)return -1;
 /* Do not restore a nonzero level to a different headset or Sony session. */
 if(row==0&&(selected_jack()!=jack_kind||!lp_idle_all_closed()))return -1;
 long expected=mixer_value(saved[row].value,type);
 if(snd_ctl_elem_write(ctl,saved[row].value)<0||snd_ctl_elem_read(ctl,saved[row].value)<0)return -1;
 return mixer_value(saved[row].value,type)==expected?0:-1;
}
/* Scope latency requests to the wired PCM lifetime. The kernel releases the
 * descriptor even if the decoder dies. No hotplug or governor writes. */
static bool wired_active;
static int wired_qos=-1;
static void wired_report(void);
static void wired_release(void){
 if(wired_qos>=0){close(wired_qos);wired_qos=-1;}
 if(wired_active){wired_active=false;wired_report();}
}
static void wired_request_latency(void){
 if(wired_qos>=0)return;
 int fd=open("/dev/cpu_dma_latency",O_WRONLY|O_CLOEXEC|O_NOFOLLOW);
 if(fd<0)return;
 struct stat st;int32_t usec=1000;
 if(fstat(fd,&st)||!S_ISCHR(st.st_mode)||write(fd,&usec,sizeof(usec))!=sizeof(usec)){close(fd);return;}
 wired_qos=fd;
}
static void wired_acquire(void){
 if(wired_active)return;
 wired_active=true;
 wired_request_latency();
 wired_report();
}
static int restore(void);
static void wired_drop(void){
 if(pcm&&restore()<0){mixer_error=true;stopping=1;}
}
static void wired_guard_restart(void){pcm4_mode_restart(&lp_mode);}
static bool wired_guard_check(void){
 if(lp_mode.failed)return false;
 if(!lp_mode.pending&&lp_mode.active&&lp_mode.ready)return true;
 snd_pcm_state_t state=snd_pcm_state(pcm);
 if(state==SND_PCM_STATE_DISCONNECTED||
    !pcm4_mode_after_start(&lp_mode,state==SND_PCM_STATE_RUNNING||state==SND_PCM_STATE_DRAINING)){
  lp_mode.failed=true;
  fprintf(stderr,"player_failure=pcm4_mode_guard\n");
  return false;
 }
 return true;
}
#include "wired_pcm.h"
static void wired_report(void){
 printf("{\"pcmBufferMs\":%u,\"pcmXruns\":%u,\"pcmSuspends\":%u,\"pcmLatency\":%d}\n",
        wired.buffer_ms,wired.xruns,wired.suspends,wired_qos>=0);
}
static bool player_mode_announce(unsigned generation){
 return printf("{\"pcm4PowerLease\":%u,\"modeBefore\":0,\"idleBefore\":1}\n",generation)>0&&fflush(stdout)==0;
}
static bool player_mode_released(unsigned generation){
 return printf("{\"pcm4PowerReleased\":%u}\n",generation)>0&&fflush(stdout)==0;
}
static int restore(void){
 int result=mixer_error?-1:0;
 bt_close();
 bool same_jack=!jack_changed&&(!jack_kind||selected_jack()==jack_kind);
 if(mixer_snapshot&&control("master volume",0,NULL,false)<0)result=-1;
 if(pcm){
  int dropped=snd_pcm_drop(pcm),closed=snd_pcm_close(pcm);pcm=NULL;
  if(dropped<0||closed<0)result=-1;
  if(dropped>=0&&closed>=0)puts("{\"pcm4Closed\":true}");
 }
 /* Acquisition can fail after changing power but before opening PCM. */
 if(lp_mode.active&&!pcm4_mode_release(&lp_mode,player_mode_released)){
  fprintf(stderr,"player_failure=pcm4_mode_restore\n");result=-1;
 }
 jack_due=0;
 wired_release();
 if(ctl){
  unsigned count=sizeof(saved)/sizeof(saved[0]);
  if(mixer_snapshot&&same_jack&&selected_jack()==jack_kind&&lp_idle_all_closed()&&
     output_restore(count,control,restore_control)<0){
   fprintf(stderr,"player_failure=mixer_restore\n");result=-1;
  }
  mixer_snapshot=false;
  for(unsigned i=0;i<count;i++)if(saved[i].value){snd_ctl_elem_value_free(saved[i].value);saved[i].value=NULL;}
  snd_ctl_close(ctl);ctl=NULL;
 }
 jack_kind=0;
 return result;
}
static bool player_pause_confirm(const char *command,bool paused){
 unsigned generation;char extra;
 if(sscanf(command,"pause-confirm %u%c",&generation,&extra)!=1||!generation)return false;
 printf("{\"pauseAck\":%u,\"pauseReady\":%s}\n",generation,
        paused&&!pcm&&!ctl&&!lp_mode.active&&!mixer_error?"true":"false");
 return true;
}
/* PCM0 and PCM4 share I2S1. Never reprogram the mixer under a Sony,
 * USB DAC or DSD session, or fall back to PCM0 on a busy device. */
static int open_pcm_format(int rate,snd_pcm_format_t format){
 if(!lp_device_matches()||!lp_idle_all_closed())return -1;
 if(lp_generation>=2147483647u||stopping||
    !pcm4_mode_acquire(&lp_mode,++lp_generation,player_mode_announce))return -1;
 if(stopping||!lp_idle_all_closed())return -1;
 if(snd_pcm_open(&pcm,"hw:0,4",SND_PCM_STREAM_PLAYBACK,SND_PCM_NONBLOCK)<0)return -1;
 if(!other_ports_free()||route()<0)return -1;
 int r=lp_configure(pcm,(unsigned)rate,format);
 if(r<0){fprintf(stderr,"PCM4 params: %s (%d Hz)\n",snd_strerror(r),rate);return -1;}
 snd_pcm_uframes_t size=0,period=0;
 if(snd_pcm_get_params(pcm,&size,&period)<0)return -1;
 wired.rate=rate;wired.channels=2;wired.bytes=format==SND_PCM_FORMAT_S16_LE?2:4;
 wired.fade=(unsigned)rate*6/1000;wired.progress=0;
 wired.buffer_ms=(uint64_t)size*1000/rate;
 /* The original jack must still be present after configuring the codec. */
 if(!jack_current())return jack_lost();
 if(!jack_wait(20)||!other_ports_free())return -1;
 if(!jack_current())return jack_lost();
 puts("{\"pcm4Open\":true,\"idleBefore\":1}");
 if(control("master volume",volume,NULL,false)<0)return -1;
 errno=0;int priority=getpriority(PRIO_PROCESS,0);
 if(!errno&&priority>-8)(void)setpriority(PRIO_PROCESS,0,-8);
 return 0;
}
static int wired_submit(void *data,unsigned frames){
 uint64_t t=clock_ms();
 if(t>=jack_due){
  if(!jack_current()||!other_ports_free())return jack_lost();
  jack_due=t+100;
 }
 wired_acquire();
 int rc=wired_write(data,frames);
 if(rc==-ETIMEDOUT)puts("{\"pcm4Stalled\":true}");
 return rc;
}
/* The validated local descriptor is pinned for this player's lifetime.
 * It has no .state sidecar and is never a growing stream. */
static unsigned long direct_bytes;
static int available(const char *path,unsigned long *bytes,unsigned long *total){
 if(direct_bytes){*bytes=*total=direct_bytes;return 1;}
 char p[512];snprintf(p,sizeof(p),"%s.state",path);FILE *f=fopen(p,"r");int status=-1;
 if(!f)return -1;int n=fscanf(f,"%lu %lu %d",bytes,total,&status);fclose(f);
 if(n!=3||!*total||*bytes>*total||*total>CLOUD_AUDIO_MAX||
    (status!=0&&status!=1)||(status==1&&*bytes!=*total))return -1;
 return status;
}
#include "flac_player.h"
/* Keep the 64 KiB MP3 input, index probe and decoder off the FLAC stack. */
static int play_mp3(int fd,const char *path) __attribute__((noinline));
int main(int argc,char **argv){
 if(argc!=3&&argc!=4)return 2;
 if(argc==4){
  balanced=!strcmp(argv[3],"balanced");pan_bluetooth=!strcmp(argv[3],"pan-bluetooth");bluetooth=pan_bluetooth||!strcmp(argv[3],"sony-bluetooth");
#ifdef ZX300_RUST_LITE
  if(!strcmp(argv[3],"stock-wired")||!strcmp(argv[3],"stock-balanced")){
   stock_codec=true;balanced=!strcmp(argv[3],"stock-balanced");
  }else
#endif
  if(!balanced&&!bluetooth)return 2;
 }
 char *end;long v=strtol(argv[2],&end,10);if(*end||v<0||v>120)return 2;volume=v;
 const char *path=argv[1];const char *prefix="/contents/.astrapod-zx300/cloud/stream-";
 const char *offline=OFFLINE "/";
 bool local=false;if(!strncmp(path,offline,strlen(offline))){const char*id=path+strlen(offline);size_t n=strspn(id,"0123456789");local=n>0&&n<=18&&!strcmp(id+n,".mp3");}
 bool direct=!local&&strncmp(path,prefix,strlen(prefix));
 if(!direct&&(strstr(path,"..")||strlen(path)>450))return 2;
 pid_t parent=getppid();if(parent==1||prctl(PR_SET_PDEATHSIG,SIGTERM)||getppid()!=parent)return 2;
 az_connect();
 signal(SIGTERM,stop);signal(SIGINT,stop);signal(SIGPIPE,stop);setvbuf(stdout,NULL,_IOLBF,0);
 int fd=local?library_open(path):direct?library_local_open(path,NULL):open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
 if(fd<0)return 2;
 if(direct){
  struct stat st;
  if(fstat(fd,&st)||st.st_size<=0||(uint64_t)st.st_size>CLOUD_AUDIO_MAX){close(fd);return 2;}
  direct_bytes=(unsigned long)st.st_size;
  /* Neither decoder may use a public .ranges/.request sibling as a stream. */
  path=NULL;
 }
 fcntl(0,F_SETFL,fcntl(0,F_GETFL)|O_NONBLOCK);
 unsigned char magic[4];if(pread(fd,magic,4,0)!=4){close(fd);return 2;}
 bool flac=!memcmp(magic,"fLaC",4);
#ifdef ZX300_RUST_LITE
 if(stock_codec&&!stock_verified(flac)){puts("{\"stockUnavailable\":true}");close(fd);return 2;}
#endif
 if(flac){
  int error=play_flac(fd,path);close(fd);if(restore()<0)error=1;printf("{\"ended\":true,\"error\":%s}\n",error?"true":"false");return error;
 }
 return play_mp3(fd,path);
}
static int play_mp3(int fd,const char *path){
 bool paused=false,seek_pending=false,fast_seek=false,buffering=false;unsigned long received=0,total=0;uint64_t offset=0,samples=0,last=0,seek_ms=0;
 struct mp3_seek_index seek_index={0};bool index_checked=false,index_valid=false;
 unsigned kbps=0;bool refill=false;
 struct stream_ranges map;int status=0,mapped=0;uint64_t checked=0;
 int rate=0,channels=0,failed=0;char command[256];size_t commands=0,buffered=0;
 unsigned char buffer[65536];mp3dec_t decoder;mp3dec_init(&decoder);mp3d_sample_t output[MINIMP3_MAX_SAMPLES_PER_FRAME];
 /* Skip validated ID3 metadata; never decode unreceived sparse bytes. */
 unsigned char header[10];if(pread(fd,header,10,0)==10&&!memcmp(header,"ID3",3)){
  if((header[6]|header[7]|header[8]|header[9])&128){close(fd);return 2;}
  offset=10+((uint64_t)header[6]<<21)+((uint64_t)header[7]<<14)+((uint64_t)header[8]<<7)+header[9];
 }
 uint64_t audio_start=offset;
#ifdef ZX300_RUST_LITE
 void *factory=stock_codec?zx_stock_mp3_new():NULL;
 if(stock_codec&&!factory){puts("{\"stockUnavailable\":true}");close(fd);return 2;}
 bool reported=false,synced=false;
#endif
 while(!stopping){
  char c;while(read(0,&c,1)==1){
   if(c=='\n'){
    command[commands]=0;commands=0;long n;
    if(!strcmp(command,"stop")){stopping=1;break;}
    if(sscanf(command,"pause %ld",&n)==1){
     if(n&&!paused&&pcm&&rate>0&&!seek_pending){
      uint64_t played=wired_played(samples);
      if(played<samples){
       seek_ms=played*1000/rate;seek_pending=true;buffered=0;kbps=0;refill=false;
       mp3dec_init(&decoder);az_epoch++;
      }
     }
     paused=n!=0;if(paused){wired_drop();if(bluetooth)bt_close();}
    }
    else if(remix_command(command)){}
    else if(player_pause_confirm(command,paused)){}
    else if(sscanf(command,"volume %ld",&n)==1 && n>=0&&n<=120)player_volume((int)n);
    else if(sscanf(command,"seek %ld",&n)==1&&n>=0&&n<=86400000){
     az_epoch++;
     seek_ms=n;seek_pending=true;buffered=0;kbps=0;refill=false;mp3dec_init(&decoder);wired_drop();if(bluetooth)bt_close();
    }
   }else if(commands<sizeof(command)-1)command[commands++]=c;else{stopping=1;break;}
  }
  uint64_t t=clock_ms();
  if(mp3_need_refresh(t,checked,buffered,seek_pending,buffering)){
   status=available(path,&received,&total);checked=t;
   if(status<0){fprintf(stderr,"player_failure=cache_state status=%d offset=%llu received=%lu total=%lu\n",status,(unsigned long long)offset,received,total);puts("{\"cacheError\":true}");failed=1;break;}
   mapped=ranges_load(path,total,&map);if(mapped<0){failed=1;puts("{\"cacheError\":true}");break;}
  }
  if(!index_checked&&received>audio_start+16384){
   unsigned char head[16384];ssize_t got=pread(fd,head,sizeof(head),(off_t)audio_start);
   if(got>0)index_valid=mp3_seek_index(&seek_index,head,(size_t)got,audio_start,total);index_checked=true;
  }
  if(seek_pending){
   remix_discontinuity();
#ifdef ZX300_RUST_LITE
   if(factory&&!zx_stock_mp3_reset(factory)){failed=1;break;}
   synced=false;
#endif
   offset=audio_start;samples=0;fast_seek=false;
   if(seek_ms&&index_valid)fast_seek=mp3_seek_plan(&seek_index,seek_ms,&offset,&samples)!=0;
   if(!rate&&fast_seek)rate=seek_index.rate;
   seek_pending=false;
  }
  uint64_t readable=mapped?ranges_end(&map,offset+buffered):received;
  if(status==0&&kbps&&!mp3_lead_ready(offset,readable,total,0,kbps))refill=true;
  bool lead_ready=mp3_lead_ready(offset,readable,total,refill,kbps);
  if(mapped&&offset+buffered<total&&(!lead_ready||readable<offset+buffered+16384)&&readable<total){
   if(!ranges_request(path,total,readable)){failed=1;break;}
  }
  if(t-last>=250){uint64_t played_ms=rate?wired_played(samples)*1000/rate:0;
   remix_report();
   if(readable>=offset&&readable<=total)
    printf("{\"leadBytes\":%llu}\n",(unsigned long long)(readable-offset));
   printf("{\"elapsed\":%llu,\"paused\":%s,\"volume\":%d,\"received\":%lu,\"total\":%lu,\"rate\":%d,\"tailReady\":%s}\n",(unsigned long long)(played_ms<seek_ms?seek_ms:played_ms),paused?"true":"false",volume,received,total,rate,readable==total?"true":"false");last=t;}
  if(paused){usleep(10000);continue;}
  if(offset+buffered<readable && buffered<16384){
   size_t want=(size_t)(readable-offset-buffered);if(want>sizeof(buffer)-buffered)want=sizeof(buffer)-buffered;
   ssize_t n=pread(fd,buffer+buffered,want,offset+buffered);
   if(n<0&&errno==EINTR)continue;
   if(n<=0){puts("{\"cacheError\":true}");failed=1;break;}
   buffered+=n;
  }
  bool end_available=offset+buffered>=total;
  if(status==0&&(!lead_ready||(buffered<8192&&!end_available)||(!buffered&&!fast_seek))){if(!buffering){if(wired_refill()<0){failed=1;break;}puts("{\"buffering\":true}");buffering=true;}usleep(20000);continue;}
  refill=false;
  if(!buffered&&(status==1||(fast_seek&&end_available)))break;
  if(buffering){puts("{\"buffering\":false}");buffering=false;}
  mp3dec_frame_info_t info={0};int frames;
#ifdef ZX300_RUST_LITE
  if(factory){
   /* minimp3 supplies header/index helpers only. The firmware owns every
    * PCM sample, including the frames discarded for seek pre-roll. */
   int skip=0,frame=stock_mp3_frame(buffer,(int)buffered,synced,&skip);
   if(!frame){
    if(end_available&&reported&&(buffered<4||!memcmp(buffer,"TAG",3)||!memcmp(buffer,"ID3",3)||
        (buffered>=8&&!memcmp(buffer,"APETAGEX",8)))){
     if(status==1||fast_seek)break;
     usleep(20000);continue;
    }
    failed=1;break;
   }
   unsigned char *h=buffer+skip;
   info.channels=HDR_IS_MONO(h)?1:2;info.hz=hdr_sample_rate_hz(h);info.bitrate_kbps=hdr_bitrate_kbps(h);
   uint32_t consumed=0;
   frames=zx_stock_mp3_read(factory,h,buffered-skip,info.hz,info.channels,output,
                            MINIMP3_MAX_SAMPLES_PER_FRAME,&consumed);
   if(frames<0||consumed!=(uint32_t)frame){failed=1;break;}
   synced=true;
   info.frame_bytes=skip+(int)consumed;
  }else
#endif
  frames=mp3dec_decode_frame(&decoder,buffer,(int)buffered,output,&info);
  if(info.frame_bytes<=0){if(status==1||(fast_seek&&end_available))break;usleep(10000);continue;}
  if((size_t)info.frame_bytes>buffered){failed=1;break;}
  buffered-=info.frame_bytes;offset+=info.frame_bytes;memmove(buffer,buffer+info.frame_bytes,buffered);
  if(!frames)continue;
  if(info.channels<1||info.channels>2||info.hz<8000||info.hz>48000){failed=1;break;}
  if(!rate)rate=info.hz;if(!channels)channels=info.channels;
  if(info.bitrate_kbps>0)kbps=(unsigned)info.bitrate_kbps;
  if(index_valid&&!seek_index.toc_valid&&info.bitrate_kbps!=(int)seek_index.kbps)index_valid=false;
  if(rate!=info.hz||channels!=info.channels){fprintf(stderr,"player_failure=format_change offset=%llu rate=%d next_rate=%d channels=%d next_channels=%d\n",(unsigned long long)offset,rate,info.hz,channels,info.channels);failed=1;break;}
#ifdef ZX300_RUST_LITE
  /* The firmware returned PCM and its decoded rate matched this frame's
   * header. A seek table, progress report or PCM output rate cannot attest it. */
  if(factory&&!reported){printf("{\"stockMp3\":true,\"stockRate\":%d}\n",info.hz);reported=true;}
#endif
  if(samples*1000/rate<seek_ms){samples+=frames;continue;}
  remix_mp3_block(output,frames,rate,channels,bluetooth,info.bitrate_kbps);
  az_submit(output,frames,rate,channels,16,0,kbps);
  if(bluetooth){
   if(bt_fd<0&&(pan_bluetooth?pan_bt_open():bt_open(rate))<0){fprintf(stderr,"Bluetooth PCM unavailable (rate=%d)\n",rate);if(!stopping&&(pan_bluetooth||rate==44100||rate==48000))puts("{\"transportError\":true}");failed=1;break;}
   int n=pan_bluetooth?pan_bt_write(output,frames,channels,rate,volume):bt_write(output,frames,channels,rate,volume);if(n<0){if(!stopping)puts("{\"transportError\":true}");failed=!stopping;break;}samples+=n;continue;
  }
  if(!pcm){if(open_pcm_format(rate,SND_PCM_FORMAT_S16_LE)<0){failed=1;break;}}
  if(channels==1)for(int i=frames-1;i>=0;i--)output[2*i+1]=output[2*i]=output[i];
  int written=wired_submit(output,(unsigned)frames);
  if(written<0){failed=1;break;}
  samples+=(unsigned)written;
 }
#ifdef ZX300_RUST_LITE
 if(factory){if(!reported&&!stopping)failed=1;zx_stock_mp3_delete(factory);}
#endif
 if(!stopping&&!failed&&wired_finish()<0)failed=1;
 close(fd);if(restore()<0)failed=1;printf("{\"ended\":true,\"error\":%s}\n",failed?"true":"false");return failed?1:0;
}
