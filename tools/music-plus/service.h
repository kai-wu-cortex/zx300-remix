/* SPDX-License-Identifier: MIT
 * Private loopback native UI service, included by the ZX300 launcher.
 * All commands map to fixed executable/verb pairs. Never executes client code.
 */
#include "cJSON.h"
#include "qrcodegen.h"
#include "headphone_name.h"
#ifndef NROOT
#define NROOT "/tmp/zx300-music-plus"
#endif
#ifndef NCACHE
#define NCACHE "/contents/.music-plus/cloud"
#endif
#include "cache.h"
#ifndef AUDIO_HOLD
#define AUDIO_HOLD "/data/rockbox-zx300/network/sony-audio"
#endif
#ifndef PAN_LOCK
#define PAN_LOCK "/tmp/zx300-pan-r22/lock"
#endif
static bool native_bluetooth(void){return access(AUDIO_HOLD,F_OK)==0;}
#ifndef PAN_AUDIO_MODE
#define PAN_AUDIO_MODE "/data/rockbox-zx300/network/pan-audio"
#endif
static bool native_pan_audio(void){return !native_bluetooth()&&access(PAN_AUDIO_MODE,F_OK)==0;}
static bool native_wireless_audio(void){return native_bluetooth()||native_pan_audio();}
#ifndef BALANCED_MODE
#define BALANCED_MODE "/data/rockbox-zx300/network/balanced-audio"
#endif
static bool native_balanced(void){return !native_wireless_audio()&&access(BALANCED_MODE,F_OK)==0;}
static const char*native_output(void){return native_bluetooth()?"sony-bluetooth":native_pan_audio()?"pan-bluetooth":native_balanced()?"balanced":"wired";}
static const char*native_volume_path(void){return native_wireless_audio()?"/data/rockbox-zx300/native-cloud-bt-volume":native_balanced()?"/data/rockbox-zx300/native-cloud-balanced-volume":"/data/rockbox-zx300/native-cloud-volume";}
static bool native_pan_owned(void){return access(PAN_LOCK,F_OK)==0;}
struct native_job {pid_t pid;char kind[24],arg[300],out[160],err[160];};
static struct {
 bool output_resume,transport_lost;uint64_t output_deadline,reconnect_deadline,reconnect_after;unsigned start_seek,reconnect_attempt,reconnect_position;
 bool download_recovering;uint64_t download_retry_at,download_deadline;unsigned download_attempt;
 bool buffering,tail_ready,active,paused,hold,waiting,ended,liked,stream_failed,offline,offline_only,clearing;bool key_down[KEY_MAX+1];uint64_t heartbeat;
 struct native_job jobs[5],stream,prefetch;
 char thumb_id[24];unsigned thumb_revision;uint64_t thumb_started;
 char prefetch_path[512],prefetch_id[24],prefetch_cached_id[24];unsigned prefetch_received,prefetch_total;int prefetch_status;bool prefetch_failed;pid_t player;int player_in,player_out,volume,index;
 char player_line[1024],stream_path[512],message[180];size_t player_used;
 unsigned revision,art_revision,lyric_revision,volume_revision,art_attempts;uint64_t art_retry_at,art_last_attempt;bool art_ready;char kind[24],result[131072],lrc[65536];
 char qr_bits[12000];int qr_size;unsigned elapsed,received,total,source_rate,source_bits,source_channels,output_bits;
 cJSON *queue;
} native={.player_in=-1,.player_out=-1,.volume=31};
static void native_line(const char *path,char *out,size_t size){out[0]=0;FILE*f=fopen(path,"r");if(!f)return;if(fgets(out,size,f))out[strcspn(out,"\r\n")]=0;fclose(f);}
static void native_read(const char *path,char *out,size_t size){out[0]=0;FILE*f=fopen(path,"rb");if(!f)return;size_t n=fread(out,1,size-1,f);fclose(f);out[n]=0;}
static const char*native_quality(void){static char q[32];native_line(CLOUD_QUALITY_FILE,q,sizeof(q));return cloud_quality_or_default(q);}
static cJSON*native_source_info(const char*path,const char*id){
 if(!strncmp(path,NCACHE "/offline/",strlen(NCACHE "/offline/"))){cJSON*m=cache_metadata(id);cJSON*q=cJSON_Duplicate(cJSON_GetObjectItemCaseSensitive(m,"quality"),true);cJSON_Delete(m);return q;}
 return *path?cache_source_info(path):NULL;
}
static bool native_id(const char*s){size_t n=strlen(s);return n>0&&n<=18&&strspn(s,"0123456789")==n;}
static const char*nstr(const cJSON*j,const char*k){cJSON*v=cJSON_GetObjectItemCaseSensitive(j,k);return cJSON_IsString(v)?v->valuestring:"";}
static int nint(cJSON*j,const char*k){cJSON*v=cJSON_GetObjectItemCaseSensitive(j,k);return cJSON_IsNumber(v)?v->valueint:0;}
#include "library.h"
static void native_cancel_timeout(pid_t *pid,int attempts){
 if(*pid<=1)return;kill(*pid,SIGTERM);
 for(int i=0;i<attempts;i++){int status;pid_t r=waitpid(*pid,&status,WNOHANG);if(r==*pid||r<0){*pid=0;return;}usleep(5000);}
 kill(*pid,SIGKILL);int status;while(waitpid(*pid,&status,0)<0&&errno==EINTR){}*pid=0;
}
static void native_cancel(pid_t *pid){native_cancel_timeout(pid,60);}
static pid_t native_spawn(const char *script,const char *verb,const char *arg,const char*out,const char*err){
 pid_t p=fork();if(p)return p;
 setenv("ZX300_PAN_NATIVE_UI","1",1);
 setenv("ZX300_CLOUD_QUALITY",native_quality(),1);
 int o=open(out,O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600),e=open(err,O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600);
 if(o<0||e<0)_exit(126);dup2(o,1);dup2(e,2);close(o);close(e);
 int null=open("/dev/null",O_RDONLY);if(null>=0){dup2(null,0);close(null);}
 /* CLOEXEC descriptors include the HTTP listener, evdev, lock, and pipes. */
 execl("/system/xbin/busybox","busybox","sh",script,verb,arg,NULL);_exit(127);
}
static bool native_job_start(int slot,const char *kind,const char *verb,const char *arg,bool network){
 struct native_job*j=&native.jobs[slot];if(j->pid)return false;
 snprintf(j->kind,sizeof(j->kind),"%s",kind);snprintf(j->arg,sizeof(j->arg),"%s",arg);
 snprintf(j->out,sizeof(j->out),NROOT "/job%d.out",slot);snprintf(j->err,sizeof(j->err),NROOT "/job%d.err",slot);
 j->pid=native_spawn(network?BASE "/network/networkctl.sh":BASE "/network/worker.sh",verb,arg,j->out,j->err);
 if(j->pid<0){j->pid=0;return false;}return true;
}
static void native_player_command(const char *cmd){if(native.player_in>=0){size_t n=strlen(cmd);if(write(native.player_in,cmd,n)!=(ssize_t)n){} }}
static void native_remove_stream(char *path){
 if(!*path)return;if(strncmp(path,NCACHE "/stream-",strlen(NCACHE "/stream-"))){*path=0;return;}
 const char*suffix[]={"",".state",".state.next",".quality",".ranges",".ranges.next",".request",".request.next"};
 for(unsigned i=0;i<sizeof(suffix)/sizeof(*suffix);i++){char p[560];snprintf(p,sizeof(p),"%s%s",path,suffix[i]);unlink(p);}*path=0;
}
/* Read producer-published bytes, including the period before the first playable
 * 64 KiB. File size is sparse reservation, never download progress. */
static int native_stream_progress(const char*path,unsigned*received,unsigned*total){
 if(!*path)return -2;char p[540];snprintf(p,sizeof(p),"%s.state",path);FILE*f=fopen(p,"r");if(!f)return -2;
 unsigned long a=0,t=0;int status=-1;int count=fscanf(f,"%lu %lu %d",&a,&t,&status);fclose(f);
 if(count!=3||!t||t>CLOUD_AUDIO_MAX||a>t||status < -1||status>1)return -2;
 *received=a;*total=t;return status;
}
static cJSON*native_song(void);
static struct {pid_t pid;char path[512];} cache_saves[2];
static void native_save_audio(const char*path,const cJSON*song,int slot){
 if(native.clearing||!song||!*path||cache_saves[slot].pid||!strcmp(cache_saves[slot].path,path)||strncmp(path,NCACHE "/stream-",strlen(NCACHE "/stream-")))return;
 unsigned received=0,total=0;if(native_stream_progress(path,&received,&total)!=1||received!=total)return;
 char prefix[96];snprintf(prefix,sizeof(prefix),NCACHE "/stream-%s-",nstr(song,"id"));if(strncmp(path,prefix,strlen(prefix)))return;
 int fd=cache_open(path);if(fd<0)return;pid_t p=fork();if(!p){cJSON*copy=cJSON_Duplicate(song,true),*q=cache_source_info(path);if(copy){cJSON_DeleteItemFromObjectCaseSensitive(copy,"quality");if(q)cJSON_AddItemToObject(copy,"quality",q);}else cJSON_Delete(q);bool ok=copy&&cache_commit(fd,copy,total);cJSON_Delete(copy);close(fd);_exit(ok?0:1);}close(fd);
 if(p>0){cache_saves[slot].pid=p;snprintf(cache_saves[slot].path,sizeof(cache_saves[slot].path),"%s",path);}
}
static void native_save_tick(void){
 for(int i=0;i<2;i++)if(cache_saves[i].pid){int s;pid_t p=waitpid(cache_saves[i].pid,&s,WNOHANG);if(p){cache_saves[i].pid=0;if(p<0||!WIFEXITED(s)||WEXITSTATUS(s))snprintf(native.message,sizeof(native.message),"离线缓存未保存，请检查存储空间");}}
 native_save_audio(native.stream_path,native_song(),0);
 cJSON*next=cJSON_GetArrayItem(native.queue,native.index+1);if(!strcmp(nstr(next,"id"),native.prefetch_id))native_save_audio(native.prefetch_path,next,1);
}
static void native_drop_prefetch(void){
 cJSON*next=cJSON_GetArrayItem(native.queue,native.index+1);if(!strcmp(nstr(next,"id"),native.prefetch_id))native_save_audio(native.prefetch_path,next,1);
 native_cancel(&native.prefetch.pid);native_remove_stream(native.prefetch_path);
 native.prefetch_id[0]=native.prefetch_cached_id[0]=0;native.prefetch_received=native.prefetch_total=0;native.prefetch_status=-2;native.prefetch_failed=false;
}
static bool native_start_stream(struct native_job*j,char*path,size_t size,const char*id,const char*slot){
 snprintf(j->out,sizeof(j->out),NROOT "/%s.out",slot);snprintf(j->err,sizeof(j->err),NROOT "/%s.err",slot);
 unlink(j->out);unlink(j->err);snprintf(j->arg,sizeof(j->arg),"%s",id);
 j->pid=native_spawn(BASE "/network/worker.sh","ui-stream",id,j->out,j->err);
 if(j->pid<=0){j->pid=0;*path=0;return false;}
 snprintf(path,size,NCACHE "/stream-%s-%ld.mp3",id,(long)j->pid);return true;
}
/* Playback belongs to the service, including while its UI is asleep. Paused
 * decoders retain their session but never hold a wake lock. */
static bool native_playback_pending(void){
 return native.player>0||native.waiting||native.output_resume||native.download_recovering;
}
static bool native_playback_wake;
static uint64_t native_wake_renew;
static void native_wake(bool hold){
 if(hold&&native_playback_wake&&now()<native_wake_renew)return;
 if(!hold&&!native_playback_wake)return;
 int fd=open(hold?"/sys/power/wake_lock":"/sys/power/wake_unlock",O_WRONLY|O_CLOEXEC);
 if(fd<0)return;
 const char*key=hold?"zx300_cloud_playback 30000000000":"zx300_cloud_playback";
 bool ok=write(fd,key,strlen(key))==(ssize_t)strlen(key);close(fd);
 if(ok){native_playback_wake=hold;native_wake_renew=now()+10000;}
}
/* A route handoff replaces only the decoder. Keep song, download and position. */
static void native_stop_decoder(void){
 native.buffering=false;native.tail_ready=false;
 native_wake(false);native_player_command("stop\n");native_cancel_timeout(&native.player,400);
 if(native.player_in>=0)close(native.player_in);if(native.player_out>=0)close(native.player_out);
 native.player_in=native.player_out=-1;native.player_used=0;
}
static void native_stop_audio(void){
 native.download_recovering=false;native.download_retry_at=native.download_deadline=0;native.download_attempt=0;
 native.output_resume=false;native.start_seek=0;native.transport_lost=false;native.reconnect_deadline=native.reconnect_after=0;native.reconnect_attempt=0;
 native_save_audio(native.stream_path,native_song(),0);
 native_stop_decoder();native_cancel(&native.stream.pid);
 native.buffering=false;native.waiting=false;native.paused=false;native.received=native.total=0;native.stream_failed=false;
 if(native.offline)native.stream_path[0]=0;else native_remove_stream(native.stream_path);native.offline=false;
}
static void native_suspend_output(void){
 native.download_recovering=false;native.download_retry_at=native.download_deadline=0;native.download_attempt=0;
 native.output_resume=native.active&&native_song()&&(native.player>0||native.waiting||native.output_resume);
 native.transport_lost=false;native.reconnect_deadline=native.reconnect_after=0;native.reconnect_attempt=0;
 native.start_seek=native.elapsed;native.output_deadline=now()+60000;
 native_stop_decoder();native.waiting=false;native.ended=false;
}
static bool native_output_ready(void){
 if(native_bluetooth())return !native_pan_owned();
 if(native_pan_audio()){
  char state[80];native_line("/tmp/zx300-pan-r22/audio-status",state,sizeof(state));state[strcspn(state," ")]=0;
  return native_pan_owned()&&(!strcmp(state,"ready")||!strcmp(state,"streaming"));
 }
 return true;
}
static void native_resume_output(void){
 if(!native.output_resume||native.jobs[0].pid||native.download_recovering)return;
 if(now()>=native.output_deadline){native.output_resume=false;native.paused=true;snprintf(native.message,sizeof(native.message),"输出设备尚未就绪，歌曲进度已保留，请重新连接设备");return;}
 if(now()<native.reconnect_after||!native_output_ready())return;
 if(native.stream_failed&&!native.offline){
  if(native_bluetooth()){native.output_resume=false;native.paused=true;snprintf(native.message,sizeof(native.message),"当前歌曲缓存未完成，无法通过原厂蓝牙续播");return;}
  char net[64];native_line("/tmp/zx300-pan-r22/status",net,sizeof(net));if(strcmp(net,"connected"))return;
  native_cancel(&native.stream.pid);native_remove_stream(native.stream_path);
  if(!native_start_stream(&native.stream,native.stream_path,sizeof(native.stream_path),nstr(native_song(),"id"),"stream"))return;
  native.stream_failed=false;
 }
 native.output_resume=false;native.waiting=true;native.message[0]=0;
}
static void native_reconnect_audio(void){
 if(!native.active||!native_wireless_audio()||!native.transport_lost)return;
 uint64_t t=now();if(!native.reconnect_deadline){native.reconnect_deadline=t+60000;native.reconnect_attempt=0;}
 native.transport_lost=false;native.ended=false;native.waiting=false;native.start_seek=native.elapsed;
 if(t>=native.reconnect_deadline){native.output_resume=false;native.paused=true;snprintf(native.message,sizeof(native.message),"蓝牙重连超时，进度已保留，请重新连接耳机");return;}
 unsigned delay=1000u<<(native.reconnect_attempt<3?native.reconnect_attempt:3);native.reconnect_attempt++;
 native.reconnect_after=t+delay;native.output_deadline=native.reconnect_deadline;native.output_resume=true;native.reconnect_position=native.elapsed;
 fprintf(stderr,"audio_reconnect attempt=%u delay_ms=%u position_ms=%u\n",native.reconnect_attempt,delay,native.elapsed);
 snprintf(native.message,sizeof(native.message),"蓝牙连接中断，正在重连并保留播放进度…");
}
/* Worker retries keep partial bytes; this second layer refreshes an expired
 * URL / failed metadata job and restarts only the decoder at the saved time. */
static bool native_schedule_download_retry(const char*error){
 if(!native.active||native.offline||native.offline_only||native_bluetooth()||
    !strstr(error,"download_retryable=1"))return false;
 uint64_t t=now();if(!native.download_deadline)native.download_deadline=t+180000;
 if(native.download_attempt>=3||t>=native.download_deadline){native.download_recovering=false;snprintf(native.message,sizeof(native.message),"网络恢复超时，歌曲进度已保留，请检查热点后继续");return false;}
 unsigned delays[]={2000,5000,10000};unsigned delay=delays[native.download_attempt++];
 native.download_retry_at=t+delay;native.download_recovering=true;native.start_seek=native.elapsed;native.ended=false;
 fprintf(stderr,"download_recover attempt=%u delay_ms=%u position_ms=%u\n",native.download_attempt,delay,native.elapsed);
 snprintf(native.message,sizeof(native.message),"下载暂时中断，正在自动重试…");return true;
}
static void native_download_recovery_tick(void){
 if(!native.download_recovering||native.player||native.stream.pid||native.paused)return;
 if(now()>=native.download_deadline){native.download_recovering=false;snprintf(native.message,sizeof(native.message),"网络恢复超时，歌曲进度已保留，请检查热点后继续");return;}
 if(now()<native.download_retry_at||(native.jobs[0].pid&&!strcmp(native.jobs[0].kind,"audio-output"))||!native_output_ready())return;
 char net[64];native_line("/tmp/zx300-pan-r22/status",net,sizeof(net));if(strcmp(net,"connected"))return;
 native_remove_stream(native.stream_path);native.received=native.total=0;
 if(!native_start_stream(&native.stream,native.stream_path,sizeof(native.stream_path),nstr(native_song(),"id"),"stream")){
  native.download_recovering=false;native_schedule_download_retry("download_retryable=1");return;
 }
 native.download_recovering=false;native.output_resume=false;native.transport_lost=false;
 native.reconnect_deadline=native.reconnect_after=0;native.reconnect_attempt=0;
 native.stream_failed=false;native.waiting=true;native.ended=false;
 snprintf(native.message,sizeof(native.message),"正在恢复下载，将从原进度继续播放…");
}
static bool native_prime_player(int fd){
 char command[96];int n=snprintf(command,sizeof(command),"seek %u\npause %d\n",native.start_seek,native.paused?1:0);
 return write(fd,command,n)==n;
}
static cJSON*native_song(void){return cJSON_GetArrayItem(native.queue,native.index);}
static bool native_art_start(void){
 const char*id=nstr(native_song(),"id");
 if(!native.active||!native_id(id)||native.jobs[1].pid||native.art_attempts>=3||native.art_ready)return false;
 if(native.art_retry_at && now()<native.art_retry_at)return false;
 native.art_attempts++;native.art_retry_at=0;native.art_last_attempt=now();
 bool ok=native_job_start(1,"art","ui-art",id,false);
 if(!ok)native.art_retry_at=now()+3000;
 return ok;
}
/* Browsing artwork has its own single worker. It must not replace the current
 * song's art job, metadata result, lyric revision or playback queue. */
static bool native_thumbnail(const char*id){
 if(!native_id(id)||native.jobs[4].pid||native.waiting||native.clearing)return false;
 char file[160];snprintf(file,sizeof(file),NCACHE "/%s.jpg",id);
 struct stat st;
 if(lstat(file,&st)==0&&S_ISREG(st.st_mode)&&st.st_size>0&&st.st_size<=1048576){
  snprintf(native.thumb_id,sizeof(native.thumb_id),"%s",id);native.thumb_revision++;return true;
 }
 char net[64];native_line("/tmp/zx300-pan-r22/status",net,sizeof(net));
 if(strcmp(net,"connected"))return false;
 bool ok=native_job_start(4,"thumbnail","ui-art",id,false);
 if(ok)native.thumb_started=now();return ok;
}
static void native_play(int index){
 if(native.output_resume||(native.jobs[0].pid&&!strcmp(native.jobs[0].kind,"audio-output"))||(native_bluetooth()&&native_pan_owned())){snprintf(native.message,sizeof(native.message),"正在交还蓝牙控制器，请稍后播放");return;}
 if(native_pan_audio()){
  char state[80];native_line("/tmp/zx300-pan-r22/audio-status",state,sizeof(state));state[strcspn(state," ")]=0;
  if(!native_pan_owned()||(strcmp(state,"ready")&&strcmp(state,"streaming"))){snprintf(native.message,sizeof(native.message),"蓝牙耳机尚未就绪，请在音频输出中连接实验耳机");return;}
 }
 int n=cJSON_GetArraySize(native.queue);if(index<0||index>=n)return;
 const char*id=nstr(cJSON_GetArrayItem(native.queue,index),"id");
 int prefetched=native_stream_progress(native.prefetch_path,&native.prefetch_received,&native.prefetch_total);
 bool reuse=*native.prefetch_id&&!strcmp(id,native.prefetch_id)&&!native.prefetch_failed&&prefetched!=-1&&
     (native.prefetch.pid>0||prefetched==1);
 native_cancel(&native.jobs[4].pid);
 native_stop_audio();native.index=index;native.elapsed=native.received=native.total=0;native.source_rate=native.source_bits=native.source_channels=native.output_bits=0;native.ended=false;native.liked=false;native.lrc[0]=0;native.lyric_revision++;
 native.message[0]=0;
 char cached[512];native.offline=(native.offline_only||native_bluetooth()||cache_matches(id,native_quality()))&&cache_ready(id,cached,sizeof(cached));
 if(native.offline){native_drop_prefetch();snprintf(native.stream_path,sizeof(native.stream_path),"%s",cached);native.waiting=true;native_stream_progress(cached,&native.received,&native.total);}
 else if(native.offline_only||native_bluetooth()){native_drop_prefetch();native.waiting=false;}
 else if(reuse){
  native.stream=native.prefetch;snprintf(native.stream_path,sizeof(native.stream_path),"%s",native.prefetch_path);
  native.received=native.prefetch_received;native.total=native.prefetch_total;native.waiting=true;
  memset(&native.prefetch,0,sizeof(native.prefetch));native.prefetch_path[0]=native.prefetch_id[0]=0;
  native.prefetch_received=native.prefetch_total=0;native.prefetch_failed=false;
 }else{
  native_drop_prefetch();native.waiting=native_start_stream(&native.stream,native.stream_path,sizeof(native.stream_path),id,"stream");
 }
 native_cancel(&native.jobs[1].pid);native_cancel(&native.jobs[2].pid);
 native.art_attempts=0;native.art_ready=false;native.art_retry_at=0;
 native_cancel(&native.jobs[3].pid);
 if(native.offline||native.offline_only||native_bluetooth()){char file[512];snprintf(file,sizeof(file),NCACHE "/%s.jpg",id);native.art_ready=access(file,R_OK)==0;native.art_attempts=3;native.art_revision++;snprintf(file,sizeof(file),NCACHE "/%s.lrc",id);native_read(file,native.lrc,sizeof(native.lrc));native.lyric_revision++;}
 else {native_art_start();native_job_start(2,"lyrics","ui-lyrics",id,false);native.liked=plus_liked(id);}
 if(!native.waiting){native.stream_failed=true;snprintf(native.message,sizeof(native.message),native_bluetooth()?"蓝牙耳机模式仅播放已缓存音乐；请先切回有线模式缓存歌曲":native.offline_only?"该歌曲缓存不完整，请联网重新播放后再试":"无法连接音源，请重试");}
}
static void native_close(void){
 native_stop_audio();native_drop_prefetch();for(int i=0;i<5;i++)native_cancel(&native.jobs[i].pid);
 native.active=false;native.clearing=false;native.hold=false;native.qr_size=0;memset(native.key_down,0,sizeof(native.key_down));
}
static void native_toggle(void){
 if(native.download_recovering){native.paused=!native.paused;if(!native.paused)native.download_deadline=now()+180000;return;}
 if(native.output_resume){native.paused=!native.paused;return;}
 if(!native.player){if(native.start_seek&&!native.waiting&&*native.stream_path){native.paused=false;native.download_attempt=0;native.download_deadline=0;native.output_resume=true;native.reconnect_deadline=native.reconnect_after=0;native.reconnect_attempt=0;native.output_deadline=now()+60000;return;}if(native.waiting){native.paused=!native.paused;return;}if(native.queue)native_play(native.index);return;}
 native.paused=!native.paused;native_player_command(native.paused?"pause 1\n":"pause 0\n");
}
static void native_volume(int v){
 if(v<0)v=0;if(v>120)v=120;native.volume=v;native.volume_revision++;char cmd[40];snprintf(cmd,sizeof(cmd),"volume %d\n",v);native_player_command(cmd);
 const char*path=native_volume_path();
 char temp[128];snprintf(temp,sizeof(temp),"%s.new",path);FILE*f=fopen(temp,"w");if(f){fprintf(f,"%d\n",v);if(!fclose(f))rename(temp,path);}
}
static void native_load_volume(void){
 char text[24];native_line(native_volume_path(),text,sizeof(text));
 char *end;long v=strtol(text,&end,10);native.volume=*text&&!*end&&v>=0&&v<=120?v:((native_wireless_audio()||native_balanced())?24:31);native.volume_revision++;
}
static void native_key(unsigned code,int value){
 if(!native.active||code>KEY_MAX)return;
 if(code==35){native.hold=value!=0;return;}
 bool was_down=native.key_down[code],pressed=value!=0&&value!=2&&!was_down;
 native.key_down[code]=value!=0;if(native.hold)return;
 if(pressed||(value==2&&was_down)){if(code==115)native_volume(native.volume+1);if(code==114)native_volume(native.volume-1);}
 if(pressed){if(code==105)native_play(native.index>0?native.index-1:0);if(code==106)native_play(native.index+1);if(code==28)native_toggle();}
}
static void native_qr(const char*text){
 uint8_t temp[qrcodegen_BUFFER_LEN_FOR_VERSION(10)],bits[qrcodegen_BUFFER_LEN_FOR_VERSION(10)];native.qr_size=0;
 if(!qrcodegen_encodeText(text,temp,bits,qrcodegen_Ecc_MEDIUM,1,10,qrcodegen_Mask_AUTO,true))return;
 int n=qrcodegen_getSize(bits);if(n*n+1>(int)sizeof(native.qr_bits))return;
 for(int y=0;y<n;y++)for(int x=0;x<n;x++)native.qr_bits[y*n+x]=qrcodegen_getModule(bits,x,y)?'1':'0';
 native.qr_bits[n*n]=0;native.qr_size=n;
}
static const char*native_error(const char*s){
 if(strstr(s,"unsupported_source_format"))return "该音源格式暂不支持，请选择其他音质";
 if(strstr(s,"quality_request_failed"))return "音质请求失败，请重试";
 if(strstr(s,"bluetooth_scan_failed"))return "蓝牙搜索未完成，请确认耳机处于配对状态后重试";
 if(strstr(s,"audio_range_rejected"))return "音源不支持续传，请重新播放当前歌曲";
 if(strstr(s,"audio_checksum_mismatch"))return "歌曲下载校验失败，请重新下载";
 if(strstr(s,"insufficient_cache_space"))return "存储空间不足，请清理播放缓存";
 if(strstr(s,"select_headphone_first"))return "请先扫描并选择实验耳机";
 if(strstr(s,"pan_audio_unavailable"))return "尚未安装热点与耳机实验后端";
 if(strstr(s,"sony_audio_in_use"))return "请先在 Sony 设置关闭蓝牙音频，再连接手机热点";
 if(strstr(s,"sony_audio_active"))return "当前为蓝牙耳机模式，请在音频输出中切回有线模式后联网";
 if(strstr(s,"sony_audio_unavailable"))return "Sony 蓝牙服务尚未恢复，请返回 Sony 设置检查蓝牙";
 if(strstr(s,"login_required"))return "请先登录网易云音乐";
 if(strstr(s,"not_available"))return "该歌曲暂无可用音源或需要相应播放权限";
 if(strstr(s,"no_lyrics"))return "这首歌暂无歌词";
 if(strstr(s,"qr_expired"))return "二维码已过期，请重新获取";
 if(strstr(s,"clock")||strstr(s,"entropy"))return "联网初始化尚未完成，请稍后重试";
 return "请求未完成，请检查网络后重试";
}
static void native_tick(void){
 native_wake(native.active&&!native.paused&&native_playback_pending());
 native_save_tick();
 /* A missing UI heartbeat expires only idle sessions, not ongoing playback,
  * buffering, a bounded download retry or an output handoff. */
 if(native.active&&!native_playback_pending()&&now()-native.heartbeat>20000)native_close();
 if(native.jobs[4].pid&&now()-native.thumb_started>30000)native_cancel(&native.jobs[4].pid);
 for(int i=0;i<5;i++){
  struct native_job*j=&native.jobs[i];if(!j->pid)continue;int status;pid_t p=waitpid(j->pid,&status,WNOHANG);if(!p)continue;j->pid=0;
  bool ok=p>0&&WIFEXITED(status)&&WEXITSTATUS(status)==0;
  if(i==4){if(ok){snprintf(native.thumb_id,sizeof(native.thumb_id),"%.18s",j->arg);native.thumb_revision++;}continue;}
  if(i==3){char liked[32];native_line(j->out,liked,sizeof(liked));native.liked=ok&&!strcmp(liked,"liked");continue;}
  if(i==1){native.art_ready=ok;if(ok)native.art_revision++;else native.art_retry_at=native.art_attempts<3?now()+(native.art_attempts==1?1500:5000):0;continue;}
  if(i==2){native_read(j->out,native.lrc,sizeof(native.lrc));if(!ok)native.lrc[0]=0;native.lyric_revision++;continue;}
  native.revision++;snprintf(native.kind,sizeof(native.kind),"%s",j->kind);
  if(ok){native_read(j->out,native.result,sizeof(native.result));native.message[0]=0;if(!strcmp(j->kind,"clear-cache"))native.clearing=false;
   if(!strcmp(j->kind,"audio-output"))native_load_volume();
   if(!strcmp(j->kind,"login")||!strcmp(j->kind,"verify")){
    char *url=strchr(native.result,'\t');if(url){url++;url[strcspn(url,"\r\n")]=0;native_qr(url);}
   }
   if(!strcmp(j->arg,nstr(native_song(),"id"))){if(!strcmp(j->kind,"like"))native.liked=true;if(!strcmp(j->kind,"unlike"))native.liked=false;}
  }else{if(!strcmp(j->kind,"audio-output")){native.output_resume=false;native.paused=true;}if(!strcmp(j->kind,"clear-cache"))native.clearing=false;char err[2048];native_read(j->err,err,sizeof(err));native.result[0]=0;snprintf(native.message,sizeof(native.message),"%s",native_error(err));}
 }
 if(native.stream.pid){int status;pid_t p=waitpid(native.stream.pid,&status,WNOHANG);if(p){native.stream.pid=0;if(p<0||!WIFEXITED(status)||WEXITSTATUS(status)){char err[2048];native_read(native.stream.err,err,sizeof(err));snprintf(native.message,sizeof(native.message),"%s",native_error(err));native.stream_failed=true;native.waiting=false;native.start_seek=native.elapsed;native.ended=false;native_player_command("stop\n");native_schedule_download_retry(err);}else{native.download_attempt=0;native.download_deadline=0;}}}
 native_resume_output();
 if(native.art_retry_at && now()>=native.art_retry_at)native_art_start();
 native_stream_progress(native.stream_path,&native.received,&native.total);
 if(native.waiting){
  char out[512];native_line(native.stream.out,out,sizeof(out));
  char prefix[100];snprintf(prefix,sizeof(prefix),"/CloudMusic/stream-%.18s-",native.stream.arg);
  if(native.offline||(!strncmp(out,prefix,strlen(prefix))&&!strstr(out,"..")&&strlen(out)<450)){
   char announced[512];snprintf(announced,sizeof(announced),NCACHE "/%s",out+12);
   if(!native.offline&&strcmp(announced,native.stream_path))return;
   struct stat st;if(stat(native.stream_path,&st)==0){
    native_wake(native.active&&!native.paused);
    int in[2]={-1,-1},output[2]={-1,-1};
    if(pipe2(in,O_CLOEXEC)==0&&pipe2(output,O_CLOEXEC)==0){
     if(!native_prime_player(in[1])){close(in[0]);close(in[1]);close(output[0]);close(output[1]);native.waiting=false;snprintf(native.message,sizeof(native.message),"无法恢复播放进度");return;}
     native.player=fork();if(!native.player){dup2(in[0],0);dup2(output[1],1);close(in[0]);close(in[1]);close(output[0]);close(output[1]);char v[12];snprintf(v,sizeof(v),"%d",native.volume);execl(BASE "/network/cloud-player","cloud-player",native.stream_path,v,native_bluetooth()?"sony-bluetooth":native_pan_audio()?"pan-bluetooth":native_balanced()?"balanced":NULL,NULL);_exit(127);}
     close(in[0]);close(output[1]);native.player_in=in[1];native.player_out=output[0];fcntl(output[0],F_SETFL,O_NONBLOCK);fcntl(in[1],F_SETFL,O_NONBLOCK);
     if(native.player<0){native.player=0;snprintf(native.message,sizeof(native.message),"无法启动播放");}else {native.message[0]=0;native.start_seek=0;}
    }else{if(in[0]>=0){close(in[0]);close(in[1]);}snprintf(native.message,sizeof(native.message),"无法创建音频通道");}
    native.waiting=false;
   }
  }
 }

 if(native.player_out>=0){char c;while(read(native.player_out,&c,1)==1){if(c=='\n'){
  native.player_line[native.player_used]=0;native.player_used=0;cJSON*j=cJSON_Parse(native.player_line);
  if(j){cJSON*v=cJSON_GetObjectItem(j,"elapsed");if(cJSON_IsNumber(v)){native.elapsed=v->valueint;if(native.reconnect_deadline&&native.elapsed>native.reconnect_position+3000){native.reconnect_deadline=native.reconnect_after=0;native.reconnect_attempt=0;}}
   cJSON*buffer=cJSON_GetObjectItem(j,"buffering");if(cJSON_IsBool(buffer))native.buffering=cJSON_IsTrue(buffer);
   cJSON*tail=cJSON_GetObjectItem(j,"tailReady");if(cJSON_IsBool(tail))native.tail_ready=cJSON_IsTrue(tail);
   if(cJSON_IsTrue(cJSON_GetObjectItem(j,"transportError")))native.transport_lost=true;
   if(nint(j,"sourceRate")>0){native.source_rate=nint(j,"sourceRate");native.source_bits=nint(j,"sourceBits");native.source_channels=nint(j,"sourceChannels");native.output_bits=nint(j,"outputBits");}
   if(cJSON_IsTrue(cJSON_GetObjectItem(j,"cacheError")))native.stream_failed=true;
   if(cJSON_IsTrue(cJSON_GetObjectItem(j,"ended"))){native.ended=true;if(cJSON_IsTrue(cJSON_GetObjectItem(j,"error")))snprintf(native.message,sizeof(native.message),native.download_recovering?"下载暂时中断，正在自动重试…":native.stream_failed?"歌曲下载中断，进度已保留，请联网后继续":"音频输出失败，请返回后重试");}cJSON_Delete(j);
  }
 }else if(native.player_used<sizeof(native.player_line)-1)native.player_line[native.player_used++]=c;}}
 if(native.player){int status;pid_t p=waitpid(native.player,&status,WNOHANG);if(p){native.player=0;native.buffering=false;if(native.player_in>=0)close(native.player_in);if(native.player_out>=0)close(native.player_out);native.player_in=native.player_out=-1;
  if(native.stream_failed){native.transport_lost=false;native.start_seek=native.elapsed;native.ended=false;}
  else if(native.transport_lost)native_reconnect_audio();
  else if(p>0&&WIFEXITED(status)&&!WEXITSTATUS(status)&&native.ended&&native.index+1<cJSON_GetArraySize(native.queue))native_play(native.index+1);
  else if(!native.ended)snprintf(native.message,sizeof(native.message),"播放进程已停止，请重试");
 }}
 native_download_recovery_tick();
 native_wake(native.active&&!native.paused&&native_playback_pending());
}
static bool native_prefetch_due(unsigned elapsed,int duration){
 if(duration<=0||elapsed>=(unsigned)duration)return false;
 unsigned lead=(unsigned)duration/4;if(lead>30000)lead=30000;
 return (unsigned)duration-elapsed<=lead;
}
/* Reserve at least the final 10 seconds (or the whole shorter tail) for
 * current playback before sharing bandwidth with the next source. */
static bool native_prefetch_buffered(int status,unsigned received,unsigned total,unsigned elapsed,int duration){
 if(status==1)return true;if(status!=0||!total||duration<=0||elapsed>=(unsigned)duration)return false;
 unsigned reserve=(unsigned)duration-elapsed;if(reserve>10000)reserve=10000;
 uint64_t horizon=(uint64_t)received*(unsigned)duration/total;
 uint64_t consumed=(uint64_t)total*elapsed/(unsigned)duration;
 return received>consumed&&received-consumed>=256u*1024u&&horizon>=elapsed+reserve;
}
static void native_prefetch_tick(void){
 if(native.buffering){if(*native.prefetch_id)native_drop_prefetch();return;}
 cJSON*next=cJSON_GetArrayItem(native.queue,native.index+1);const char*id=nstr(next,"id");
 if(*native.prefetch_id && strcmp(native.prefetch_id,id))native_drop_prefetch();
 if(*native.prefetch_id){
  native.prefetch_status=native_stream_progress(native.prefetch_path,&native.prefetch_received,&native.prefetch_total);
  if(native.prefetch_status==-1)native.prefetch_failed=true;
  if(native.prefetch.pid){int status;pid_t p=waitpid(native.prefetch.pid,&status,WNOHANG);if(p){native.prefetch.pid=0;
   native.prefetch_status=native_stream_progress(native.prefetch_path,&native.prefetch_received,&native.prefetch_total);
   native.prefetch_failed=p<0||!WIFEXITED(status)||WEXITSTATUS(status)!=0||native.prefetch_status!=1;
  }}return;
 }
 if(native.offline_only||native_bluetooth()||(*native.prefetch_cached_id&&!strcmp(id,native.prefetch_cached_id)))return;
 if(!native.active||!native.player||native.paused||!native_id(id)||!native_prefetch_due(native.elapsed,nint(native_song(),"duration")))return;
 int stream_status=native_stream_progress(native.stream_path,&native.received,&native.total);
 if(stream_status<0||(!native.tail_ready&&!native_prefetch_buffered(stream_status,native.received,native.total,native.elapsed,nint(native_song(),"duration"))))return;
 char cached_next[512];if(cache_matches(id,native_quality())&&cache_ready(id,cached_next,sizeof(cached_next))){snprintf(native.prefetch_cached_id,sizeof(native.prefetch_cached_id),"%s",id);return;}
 snprintf(native.prefetch_id,sizeof(native.prefetch_id),"%s",id);native.prefetch_status=-2;
 native.prefetch_failed=!native_start_stream(&native.prefetch,native.prefetch_path,sizeof(native.prefetch_path),id,"prefetch");
}

static cJSON*native_state(void){
 cJSON*j=cJSON_CreateObject();char net[64],phone[64];native_line("/tmp/zx300-pan-r22/status",net,sizeof(net));native_line("/data/rockbox-zx300/network/phone",phone,sizeof(phone));
 struct stat off;bool request_off=stat("/tmp/zx300-pan-r22/sony-off-request",&off)==0&&time(NULL)>=off.st_mtime&&time(NULL)-off.st_mtime<15;
 cJSON_AddBoolToObject(j,"sonyPowerOffRequested",request_off);
 cJSON_AddStringToObject(j,"audioOutput",native_output());cJSON_AddBoolToObject(j,"panOwned",native_pan_owned());
 cJSON_AddBoolToObject(j,"panAudioAvailable",access(BASE "/network/client-audio",X_OK)==0);
 char audio_status[80];native_line("/tmp/zx300-pan-r22/audio-status",audio_status,sizeof(audio_status));audio_status[strcspn(audio_status," ")]=0;
 cJSON_AddStringToObject(j,"panAudioStatus",native_pan_audio()&&native_pan_owned()?audio_status:"");
 char headphone[256];headphone_name("/data/rockbox-zx300/network/headphone","/data/rockbox-zx300/network/headphone-info","/tmp/zx300-pan-r22/scan.log",headphone,sizeof(headphone));
 cJSON_AddStringToObject(j,"headphoneName",headphone);
 char phone_name[256];headphone_name("/data/rockbox-zx300/network/phone","/data/rockbox-zx300/network/phone-info","/tmp/zx300-pan-r22/scan.log",phone_name,sizeof(phone_name));
 cJSON_AddStringToObject(j,"phoneName",phone_name);
 cJSON_AddBoolToObject(j,"sourceEnabled",plus_enabled());
 cJSON_AddStringToObject(j,"sourceStatus","尚未检测");
 cJSON_AddStringToObject(j,"quality",native_quality());cJSON*q=native_source_info(native.stream_path,nstr(native_song(),"id"));if(q)cJSON_AddItemToObject(j,"sourceQuality",q);
 cJSON_AddNumberToObject(j,"sourceRate",native.source_rate);cJSON_AddNumberToObject(j,"sourceBits",native.source_bits);cJSON_AddNumberToObject(j,"sourceChannels",native.source_channels);cJSON_AddNumberToObject(j,"outputBits",native.output_bits);
 cJSON_AddBoolToObject(j,"active",native.active);cJSON_AddBoolToObject(j,"hold",native.hold);cJSON_AddBoolToObject(j,"busy",native.jobs[0].pid!=0||native.output_resume);cJSON_AddBoolToObject(j,"outputSwitching",native.output_resume);cJSON_AddBoolToObject(j,"audioReconnecting",native.output_resume&&native.reconnect_deadline!=0);
 cJSON_AddBoolToObject(j,"downloadRecovering",native.download_recovering);cJSON_AddNumberToObject(j,"downloadAttempt",native.download_attempt);
 cJSON_AddBoolToObject(j,"thumbnailBusy",native.jobs[4].pid!=0);cJSON_AddStringToObject(j,"thumbnailId",native.thumb_id);cJSON_AddNumberToObject(j,"thumbnailRevision",native.thumb_revision);
 cJSON_AddBoolToObject(j,"autoConnect",!native_bluetooth()&&access("/data/rockbox-zx300/network/autoconnect",F_OK)==0);cJSON_AddStringToObject(j,"network",net);cJSON_AddStringToObject(j,"phone",phone);cJSON_AddStringToObject(j,"message",native.message);
 cJSON_AddNumberToObject(j,"revision",native.revision);cJSON_AddStringToObject(j,"kind",native.kind);cJSON_AddStringToObject(j,"result",native.result);
 cJSON_AddNumberToObject(j,"qrSize",native.qr_size);cJSON_AddStringToObject(j,"qrBits",native.qr_size?native.qr_bits:"");
 cJSON_AddNumberToObject(j,"volumeRevision",native.volume_revision);
 cJSON_AddStringToObject(j,"artState",native.art_ready?"ready":native.jobs[1].pid||native.art_attempts<3?"loading":"failed");
 cJSON_AddNumberToObject(j,"artRevision",native.art_revision);cJSON_AddNumberToObject(j,"lyricRevision",native.lyric_revision);cJSON_AddStringToObject(j,"lyrics",native.lrc);
 cJSON *p=cJSON_AddObjectToObject(j,"player");cJSON *song=native_song();if(song)cJSON_AddItemToObject(p,"song",cJSON_Duplicate(song,true));
 cJSON_AddBoolToObject(p,"offline",native.offline);cJSON_AddBoolToObject(p,"offlineOnly",native.offline_only);
 cJSON_AddNumberToObject(p,"elapsed",native.elapsed);cJSON_AddNumberToObject(p,"volume",native.volume);cJSON_AddBoolToObject(p,"paused",native.paused);
 cJSON_AddBoolToObject(p,"running",native.player!=0);cJSON_AddBoolToObject(p,"waiting",native.waiting||native.output_resume||native.download_recovering||native.buffering);cJSON_AddBoolToObject(p,"liked",native.liked);
 cJSON_AddNumberToObject(p,"received",native.received);cJSON_AddNumberToObject(p,"total",native.total);cJSON_AddNumberToObject(p,"index",native.index);
 cJSON *cache=cJSON_AddObjectToObject(j,"cache");bool next=*native.prefetch_id!=0&&!native.download_recovering&&!native.stream_failed;
 unsigned received=next?native.prefetch_received:native.received,total=next?native.prefetch_total:native.total;
 const char*phase=next?(native.prefetch_failed?"failed":native.prefetch_status==1?"complete":total?"downloading":"connecting"):
     (native.download_recovering?"retrying":native.stream_failed?"failed":native.waiting&&!total?"connecting":total&&received==total&&native_stream_progress(native.stream_path,&native.received,&native.total)==1?"complete":total?"downloading":"idle");
 cJSON_AddStringToObject(cache,"target",next?"next":"current");cJSON_AddStringToObject(cache,"phase",phase);
 cJSON_AddStringToObject(cache,"songId",next?native.prefetch_id:nstr(song,"id"));
 cJSON_AddNumberToObject(cache,"received",received);cJSON_AddNumberToObject(cache,"total",total);
 cJSON_AddNumberToObject(cache,"percent",total?(int)((uint64_t)received*100/total):-1);
 if(native.queue)cJSON_AddItemToObject(j,"queue",cJSON_Duplicate(native.queue,true));return j;
}
static bool native_cache_job(bool clear,unsigned offset){
 struct native_job*j=&native.jobs[0];if(j->pid)return false;
 if(clear){native.clearing=true;native_stop_audio();native_drop_prefetch();for(int i=0;i<2;i++){native_cancel(&cache_saves[i].pid);cache_saves[i].path[0]=0;}cJSON_Delete(native.queue);native.queue=NULL;native.index=0;native.offline_only=false;}
 snprintf(j->kind,sizeof(j->kind),"%s",clear?"clear-cache":"cached");snprintf(j->out,sizeof(j->out),NROOT "/job0.out");snprintf(j->err,sizeof(j->err),NROOT "/job0.err");
 j->pid=fork();if(!j->pid){
  int fd=open(j->out,O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600);if(fd<0)_exit(1);
  int failed=0;if(clear){failed=cache_clear_directory(OFFLINE,true)+cache_clear_directory(NCACHE,false);}else cache_import_legacy();
  cJSON*result=cache_catalog(offset);cJSON_AddNumberToObject(result,"failed",failed);char*data=cJSON_PrintUnformatted(result);bool ok=data&&write(fd,data,strlen(data))==(ssize_t)strlen(data);free(data);cJSON_Delete(result);close(fd);_exit(ok?0:1);
 }
 if(j->pid<0){j->pid=0;native.clearing=false;return false;}return true;
}
static bool native_action(cJSON*j){
 const char*cmd=nstr(j,"command"),*arg=nstr(j,"arg");if(strlen(arg)>256)return false;
 if(!strcmp(cmd,"close")){native_close();return true;}
 /* A Sony-settings guard can release PAN without opening the music app. */
 if(!strcmp(cmd,"audio-output")){
  if(strcmp(arg,"bluetooth")&&strcmp(arg,"wired")&&strcmp(arg,"balanced")&&strcmp(arg,"pan-bluetooth"))return false;
  if(native.jobs[0].pid||native.clearing||(native.output_resume&&!native.reconnect_deadline))return false;
  if(!strcmp(native_output(),!strcmp(arg,"bluetooth")?"sony-bluetooth":arg))return true;
  /* The original Sony stack cannot keep PAN online. Do not destroy a working
   * stream that has not downloaded enough to survive that radio handoff. */
  if(!strcmp(arg,"bluetooth")&&native.active&&(native.player||native.waiting)&&!native.offline){
   unsigned received=0,total=0;
   if(native_stream_progress(native.stream_path,&received,&total)!=1||received!=total){snprintf(native.message,sizeof(native.message),"请等当前歌曲缓存完成，或选择热点 + 蓝牙耳机继续在线播放");return true;}
  }
  native_suspend_output();
  for(int i=1;i<5;i++)native_cancel(&native.jobs[i].pid);
  bool started=native_job_start(0,"audio-output","audio",arg,true);if(!started){native.output_resume=false;native.paused=true;}return started;
 }
 if(!native.active)return false;
 if(native.output_resume&&strcmp(cmd,"toggle")&&strcmp(cmd,"volume")&&strcmp(cmd,"seek"))return false;
 if(!strcmp(cmd,"cached")){char*end;unsigned long offset=strtoul(*arg?arg:"0",&end,10);if(*end||offset>1000000)return false;return native_cache_job(false,offset);}
 if(!strcmp(cmd,"clear-cache")){if(!cJSON_IsTrue(cJSON_GetObjectItem(j,"confirm")))return false;return native_cache_job(true,0);}
 if(!strcmp(cmd,"login")||!strcmp(cmd,"login-poll")||!strcmp(cmd,"account")||!strcmp(cmd,"logout")||!strcmp(cmd,"verify")||!strcmp(cmd,"playlists")||!strcmp(cmd,"playlist"))return false;
 if(!strcmp(cmd,"source-select")){if(strcmp(arg,"on")&&strcmp(arg,"off"))return false;cJSON*r=plus_read();if(!r)return false;cJSON_ReplaceItemInObject(r,"netease",cJSON_CreateBool(!strcmp(arg,"on")));bool ok=plus_write(r);cJSON_Delete(r);return ok;}
 if(!strcmp(cmd,"search")&&!plus_enabled()){snprintf(native.message,sizeof(native.message),"请先勾选音乐来源");return false;}
 if(!strcmp(cmd,"like")||!strcmp(cmd,"unlike")){bool add=!strcmp(cmd,"like");if(!plus_favorite(cJSON_GetObjectItem(j,"song"),add))return false;native.liked=plus_liked(nstr(native_song(),"id"));native.revision++;return true;}
 if(!strcmp(cmd,"favorites")){char*end;unsigned long offset=strtoul(*arg?arg:"0",&end,10);if(*end||offset>200)return false;cJSON*r=plus_read();if(!r)return false;cJSON*a=cJSON_GetObjectItem(r,"favorites"),*result=cJSON_CreateObject(),*items=cJSON_AddArrayToObject(result,"items");cJSON_AddNumberToObject(result,"total",cJSON_GetArraySize(a));cJSON_AddNumberToObject(result,"offset",offset);for(unsigned i=offset;i<(unsigned)cJSON_GetArraySize(a)&&i<offset+20;i++)cJSON_AddItemToArray(items,cJSON_Duplicate(cJSON_GetArrayItem(a,i),true));char*text=cJSON_PrintUnformatted(result);bool ok=text&&strlen(text)<sizeof(native.result);if(ok){snprintf(native.result,sizeof(native.result),"%s",text);snprintf(native.kind,sizeof(native.kind),"favorites");native.revision++;}free(text);cJSON_Delete(result);cJSON_Delete(r);return ok;}
 if(native.clearing)return false;
 if(!strcmp(cmd,"thumbnail"))return native_thumbnail(arg);
 if(!strcmp(cmd,"cancel")){if(!strcmp(native.jobs[0].kind,"audio-output"))return false;native_cancel(&native.jobs[0].pid);return true;}
 if(!strcmp(cmd,"art")){
  if(strcmp(arg,nstr(native_song(),"id"))||!native_id(arg))return false;
  bool bad=cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(j,"bad"));
  if(bad&&native.art_ready){char file[160];snprintf(file,sizeof(file),NCACHE "/%s.jpg",arg);unlink(file);native.art_ready=false;native.art_retry_at=0;}
  if(!bad&&native.art_attempts>=3&&!native.jobs[1].pid&&now()-native.art_last_attempt>=5000){native.art_attempts=0;native.art_retry_at=0;}
  native_art_start();return true;
 }
 if(!strcmp(cmd,"quality")){
  if(!cloud_quality_valid(arg)||native.clearing)return false;
  char tmp[256];snprintf(tmp,sizeof(tmp),"%s.new",CLOUD_QUALITY_FILE);
  if(!cache_write(tmp,arg)||rename(tmp,CLOUD_QUALITY_FILE)){unlink(tmp);snprintf(native.message,sizeof(native.message),"音质设置未保存，请重试");return false;}
  native_drop_prefetch();native.message[0]=0;snprintf(native.kind,sizeof(native.kind),"quality");native.revision++;return true;
 }
 if(!strcmp(cmd,"toggle")){native_toggle();return true;}
 if(!strcmp(cmd,"previous")){native_play(native.index>0?native.index-1:0);return true;}
 if(!strcmp(cmd,"next")){native_play(native.index+1);return true;}
 if(!strcmp(cmd,"volume")){int v=nint(j,"value");if(v<0||v>120)return false;native_volume(v);return true;}
 if(!strcmp(cmd,"seek")){int v=nint(j,"value");if(v<0||v>86400000)return false;int duration=nint(native_song(),"duration");if(duration>0&&v>duration)v=duration;native_drop_prefetch();native.tail_ready=false;native.elapsed=v;if(native.output_resume||native.download_recovering||(!native.player&&native.waiting))native.start_seek=v;else{char buf[40];snprintf(buf,sizeof(buf),"seek %d\n",v);native_player_command(buf);}return true;}
 if(!strcmp(cmd,"enqueue")){
  cJSON*song=cJSON_GetObjectItem(j,"song");if(!plus_playable(song)||!native_id(nstr(song,"id"))||strlen(nstr(song,"name"))>512||strlen(nstr(song,"artist"))>512||!native.queue)return false;
  if(cJSON_GetArraySize(native.queue)>=20)cJSON_DeleteItemFromArray(native.queue,19);
  native_drop_prefetch();return cJSON_InsertItemInArray(native.queue,native.index+1,cJSON_Duplicate(song,true));
 }
 if(!strcmp(cmd,"play")){
  cJSON*q=cJSON_GetObjectItem(j,"queue");int count=cJSON_GetArraySize(q),index=nint(j,"index");if(!cJSON_IsArray(q)||count<1||count>20||index<0||index>=count)return false;
  for(int i=0;i<count;i++){cJSON*s=cJSON_GetArrayItem(q,i);if(!plus_playable(s)||!native_id(nstr(s,"id"))||strlen(nstr(s,"name"))>512||strlen(nstr(s,"artist"))>512||nint(s,"duration")<0)return false;}
  cJSON*copy=cJSON_Duplicate(q,true);if(!copy)return false;native_stop_audio();native_drop_prefetch();cJSON_Delete(native.queue);native.queue=copy;native.offline_only=cJSON_IsTrue(cJSON_GetObjectItem(j,"offline"));native_play(index);return true;
 }
 struct {const char*cmd,*verb;bool network;} verbs[]={
 {"search","ui-search",false},{"account","ui-account",false},{"favorites","ui-favorites",false},{"playlists","ui-playlists",false},{"playlist","ui-playlist",false},
 {"login","ui-login",false},{"login-poll","ui-login-poll",false},{"verify","ui-verify",false},{"logout","ui-logout",false},{"like","ui-like",false},{"unlike","ui-unlike",false},
 {"scan","scan",true},{"scan-headphones","scan",true},{"select-headphone","select-headphone",true},{"select-phone","select",true},{"connect","connect",true},{"disconnect","disconnect",true}};
 for(unsigned i=0;i<sizeof(verbs)/sizeof(verbs[0]);i++)if(!strcmp(cmd,verbs[i].cmd))return native_job_start(0,cmd,verbs[i].verb,arg,verbs[i].network);
 return false;
}
