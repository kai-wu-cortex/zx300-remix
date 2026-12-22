#define _GNU_SOURCE
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <linux/input.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <unistd.h>
#include <time.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <arpa/inet.h>
#define BASE "/nonexistent-native-cloud-test"
static char test_phone_path[]="/tmp/zx300-test-peer-XXXXXX";
#define NPHONE test_phone_path
#ifdef ZX300_RUST_LITE
static char test_dsp_dir[]="/tmp/zx300-test-dsp-XXXXXX";
#define CLOUD_DSP_DIR test_dsp_dir
#endif
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
static bool audio_idle(void){return true;}
#if defined(ZX300_RUST_LITE) && (!defined(NCACHE) || defined(NETEASE_MUSIC_ROOT))
static bool cloud_keys_released=true,test_audio_idle=true;
static inline bool audio_idle_checked(bool strict){assert(strict);return test_audio_idle;}
#endif
static char cloud_prefix[80]="/capability/";
#include "service.h"
#include "http.h"
#include "test_artwork_fixture.h"
static void check_daily(void){
 cJSON *j=cJSON_Parse("{\"command\":\"daily\"}");
 assert(!native_action(j));
 cJSON_AddNumberToObject(j,"arg",0);assert(!native_action(j));
 const char *bad[]={"-20","+20"," 20","20:1","20\n","1","100020","999999999999999999"};
 for(size_t i=0;i<sizeof(bad)/sizeof(*bad);i++){
  cJSON_ReplaceItemInObject(j,"arg",cJSON_CreateString(bad[i]));
  assert(!native_action(j)&&!native.jobs[0].pid);
 }
 cJSON_ReplaceItemInObject(j,"arg",cJSON_CreateString("0"));
 native.active=false;assert(!native_action(j));native.active=true;
 native.output_resume=true;assert(!native_action(j));native.output_resume=false;
 native.clearing=true;assert(!native_action(j));native.clearing=false;
 /* BASE deliberately points to a missing worker. Inspect dispatch before
  * reaping the child, without reaching the live service or touching login. */
 for(int i=0;i<2;i++){
  const char *offset=i?"20":"0";
  cJSON_ReplaceItemInObject(j,"arg",cJSON_CreateString(offset));
  assert(native_action(j));
  struct native_job *job=&native.jobs[0];
  assert(job->pid>1&&!strcmp(job->kind,"daily")&&!strcmp(job->arg,offset));
  assert(!native_action(j));
  native_cancel(&job->pid);assert(!job->pid);
 }
 cJSON_Delete(j);
 assert(strstr(native_job_error("daily","error=login_required"),"登录"));
 assert(strstr(native_job_error("daily","error=collection_request_failed"),"每日推荐"));
 assert(strstr(native_job_error("daily","error=account_unavailable"),"网络"));
}
static void check_forget_phone(void){
 int fd=mkstemp(test_phone_path);assert(fd>=0);
 assert(write(fd,"00:11:22:33:44:ab\n",18)==18);close(fd);
 cJSON *j=cJSON_Parse("{\"command\":\"forget-phone\",\"arg\":\"00:11:22:33:44:AB\"}");
 assert(!native_action(j));
 cJSON_AddNumberToObject(j,"confirm",1);assert(!native_action(j));
 cJSON_ReplaceItemInObject(j,"confirm",cJSON_CreateTrue());
 assert(native_confirm_phone(j,nstr(j,"arg")));
 cJSON_ReplaceItemInObject(j,"arg",cJSON_CreateString("00:11:22:33:44:AB\n"));
 assert(!native_action(j));
 cJSON_ReplaceItemInObject(j,"arg",cJSON_CreateString("00:11:22:33:44:AC"));
 assert(!native_action(j)); /* Selection changed while the dialog was open. */
 cJSON_ReplaceItemInObject(j,"arg",cJSON_CreateString("00:11:22:33:44:AB"));
 native.active=false;assert(!native_action(j));native.active=true;
 native.hold=true;assert(!native_action(j));native.hold=false;
 batch.running=true;assert(!native_action(j));batch.running=false;
 native.output_resume=true;assert(!native_action(j));native.output_resume=false;
 native.download_recovering=true;assert(!native_action(j));native.download_recovering=false;
 native.player=1;assert(!native_action(j));native.paused=true;
 assert(native_confirm_phone(j,nstr(j,"arg")));
 native.buffering=true;assert(!native_action(j));native.buffering=false;
 native.prefetch.pid=1;assert(!native_action(j));native.prefetch.pid=0;
 native.stream.pid=1;assert(!native_action(j));native.stream.pid=0;
 native.player=0;native.paused=false;
 cJSON *s=native_state();assert(cJSON_IsTrue(cJSON_GetObjectItem(s,"canForgetPhone")));cJSON_Delete(s);
 unlink(test_phone_path);assert(!native_action(j));cJSON_Delete(j);
 /* Neither a queued control nor app close may cancel an accepted removal. */
 pid_t child=fork();assert(child>=0);if(!child)_exit(0);
 native.jobs[0].pid=child;strcpy(native.jobs[0].kind,"forget-phone");
 j=cJSON_Parse("{\"command\":\"cancel\"}");assert(!native_action(j));cJSON_Delete(j);
 native.waiting=true;native.paused=true;native_toggle();assert(native.paused);
 native_close();assert(native.jobs[0].pid==child);
 assert(waitpid(child,NULL,0)==child);native.jobs[0].pid=0;native.jobs[0].kind[0]=0;
 native.active=true;
}
#ifdef ZX_STOCK_DIRECT
static void check_stock_status(const char *expected,int hz){
 uint32_t cursor=native.queue_revision;
 cJSON *full=native_state(),*fast=native_status(false,false,&cursor);
 assert(cJSON_IsTrue(cJSON_GetObjectItem(fast,"stockDirect")));
 assert(!strcmp(nstr(full,"stockDecoded"),expected));
 assert(!strcmp(nstr(fast,"stockDecoded"),expected));
 assert(cJSON_GetNumberValue(cJSON_GetObjectItem(full,"stockRate"))==hz);
 assert(cJSON_GetNumberValue(cJSON_GetObjectItem(fast,"stockRate"))==hz);
 cJSON_Delete(full);cJSON_Delete(fast);
}
static void check_stock_playback(void){
 /* No stream job, child process or audio device. Only the live descriptor's
  * events are allowed to confirm the codec on full and fast status polls. */
 assert(!native.player&&native.player_in<0&&native.player_out<0);
 native.stock_wired=true;
 /* A second player can acquire the output while a download finishes. */
 test_audio_idle=false;
 assert(!decoder_launch()&&!native.player&&native.player_in<0&&native.player_out<0);
 test_audio_idle=true;
 native_stock_begin(stock_route(true,native_output()),nstr(native_song(),"id"));
 native.player=getpid();
 decoder_retired_event("{\"stockMp3\":true,\"stockRate\":44100}");
 decoder_event("{\"stockFlac\":1,\"stockRate\":96000}");
 decoder_event("{\"sourceRate\":192000,\"rate\":48000,\"stockRate\":44100}");
 assert(native.stock==STOCK_PENDING&&!native.stock_rate);
 check_stock_status("pending",0);
 decoder_event("{\"stockFlac\":true,\"stockRate\":96000}");
 check_stock_status("flac",96000);
 decoder_event("{\"sourceRate\":44100,\"rate\":48000}");
 assert(native.source_rate==44100);
 check_stock_status("flac",96000);
 /* PID remains live while paused, recovering or draining the last event. */
 native.paused=true;check_stock_status("",0);native.paused=false;
 native.buffering=true;check_stock_status("",0);native.buffering=false;
 native.output_resume=true;check_stock_status("",0);native.output_resume=false;
 native.stream_failed=true;check_stock_status("",0);native.stream_failed=false;
 native.offline=true;check_stock_status("flac",96000);native.offline=false;
 int playing_index=native.index;
 native.index=1;check_stock_status("",0);native.index=playing_index;
 check_stock_status("flac",96000);
 decoder_event("{\"ended\":true,\"error\":true}");
 check_stock_status("",0);
 native.ended=native.decoder_error=false;
 decoder_event("{\"stockMp3\":true}");
 assert(native.stock==STOCK_MISSING&&!native.stock_rate);
 decoder_detach();
 native_stock_begin(stock_route(true,native_output()),nstr(native_song(),"id"));
 native.player=getpid();
 decoder_retired_event("{\"stockFlac\":true,\"stockRate\":192000}");
 check_stock_status("pending",0);
 decoder_event("{\"stockMp3\":true,\"stockRate\":44100}");
 check_stock_status("mp3",44100);
 decoder_event("{\"stockMp3\":true,\"stockRate\":48000}");
 check_stock_status("mp3",0);
 decoder_event("{\"stockMp3\":true,\"stockRate\":44100}");
 check_stock_status("mp3",0);
 const char *unverified[]={"{\"stockMp3\":true}","{\"stockMp3\":true,\"stockRate\":44101}",
   "{\"stockMp3\":true,\"stockRate\":96000}","{\"stockMp3\":true,\"stockRate\":\"44100\"}",
   "{\"stockFlac\":true,\"stockRate\":44100.1}","{\"stockFlac\":true,\"stockRate\":192001}"};
 for(unsigned i=0;i<sizeof(unverified)/sizeof(*unverified);i++){
  native_stock_begin(stock_route(true,native_output()),nstr(native_song(),"id"));
  decoder_event(unverified[i]);
  assert(!native.stock_rate);
 }
 native.source_rate=0;
 decoder_detach();native.stock_wired=false;
 decoder_event("{\"stockFlac\":true}");
 assert(!native.player&&native.stock==STOCK_NONE);
 check_stock_status("",0);
 native_stop_audio();
}
#endif
static void check_bluetooth_gate(void){
 int bfd=open(BALANCED_MODE,O_WRONLY|O_CREAT|O_TRUNC,0600);assert(bfd>=0);close(bfd);
 assert(native_balanced()&&!strcmp(native_output(),"balanced"));assert(strstr(native_volume_path(),"balanced-volume"));
#ifdef ZX_STOCK_DIRECT
 check_stock_playback();
#endif
 bool active=native.active;native.active=false;
 cJSON*j=cJSON_Parse("{\"command\":\"audio-output\",\"arg\":\"unknown\"}");assert(!native_action(j));cJSON_Delete(j);native.active=active;
 int fd=open(AUDIO_HOLD,O_WRONLY|O_CREAT|O_TRUNC,0600);assert(fd>=0);close(fd);
 assert(native_bluetooth()&&!native_balanced()&&!strcmp(native_output(),"sony-bluetooth"));native_play(0);assert(!native.waiting&&!native.stream.pid&&!native.player);assert(strstr(native.message,"缓存"));
 cJSON*s=native_state();assert(!strcmp(nstr(s,"audioOutput"),"sony-bluetooth"));assert(cJSON_IsFalse(cJSON_GetObjectItem(s,"autoConnect")));cJSON_Delete(s);
 native.heartbeat=now();unlink(AUDIO_HOLD);native.stream_failed=false;native.art_attempts=0;native.message[0]=0;
 fd=open(PAN_AUDIO_MODE,O_WRONLY|O_CREAT|O_TRUNC,0600);assert(fd>=0);close(fd);
 assert(native_pan_audio()&&native_wireless_audio()&&!native_bluetooth());
 native_play(0);assert(!native.player&&!native.stream.pid);assert(strstr(native.message,"尚未就绪"));native.message[0]=0;
 s=native_state();assert(!strcmp(nstr(s,"audioOutput"),"pan-bluetooth"));cJSON_Delete(s);
 unlink(PAN_AUDIO_MODE);assert(!native_wireless_audio()&&native_balanced());
 unlink(BALANCED_MODE);assert(!native_balanced()&&!strcmp(native_output(),"wired"));
#ifdef ZX_STOCK_DIRECT
 check_stock_playback();
#endif
}
static void check_output_resume(void){
 cJSON *queue=native.queue;native.active=true;native.waiting=true;native.paused=false;native.elapsed=65432;native.index=0;
 cJSON *invalid=cJSON_Parse("{\"command\":\"seek\",\"value\":\"5400\"}");
 assert(!native_action(invalid)&&native.elapsed==65432);cJSON_Delete(invalid);
 int old_volume=native.volume;
 invalid=cJSON_Parse("{\"command\":\"volume\"}");
 assert(!native_action(invalid)&&native.volume==old_volume);cJSON_Delete(invalid);
 invalid=cJSON_Parse("{\"command\":\"volume\",\"value\":119.9}");
 assert(!native_action(invalid)&&native.volume==old_volume);cJSON_Delete(invalid);
 cJSON *request=cJSON_Parse("{\"command\":\"audio-output\",\"arg\":\"bluetooth\"}");
 assert(native_action(request));cJSON_Delete(request);assert(native.waiting&&!native.output_resume&&!native.jobs[0].pid&&native.elapsed==65432);native.message[0]=0;
 strcpy(native.stream_path,NCACHE "/stream-123-test.mp3");native.received=4096;native.total=8192;
 native_suspend_output();assert(native.output_resume&&!native.waiting&&native.start_seek==65432&&native.elapsed==65432);
 assert(native.queue==queue&&!strcmp(native.stream_path,NCACHE "/stream-123-test.mp3")&&native.received==4096);
 native.jobs[0].pid=123;native_resume_output();assert(native.output_resume&&!native.waiting);native.jobs[0].pid=0;
 native_toggle();assert(native.paused);native_resume_output();assert(native.waiting&&!native.output_resume&&native.paused);
 /* A resumed decoder starts a fresh pause generation. It must acknowledge
  * pause before the service can release the audio wake lock. */
 int fds[2];assert(!pipe(fds));assert(native_prime_player(fds[1]));close(fds[1]);
 const char expected[]="seek 65432\npause 1\npause-confirm 1\n";
 char commands[96]={0};
 assert(read(fds[0],commands,sizeof(commands))==(ssize_t)sizeof(expected)-1);
 assert(!memcmp(commands,expected,sizeof(expected)-1));
 assert(read(fds[0],commands,sizeof(commands))==0);close(fds[0]);
#ifdef ZX300_RUST_LITE
 cJSON *fx=cJSON_Parse("{\"command\":\"remix-dsp\",\"arg\":\"8\"}");
 assert(!native_action(fx));cJSON_Delete(fx);
 fx=cJSON_Parse("{\"command\":\"remix-dsp\",\"arg\":\"5\"}");
#ifdef ZX_STOCK_DIRECT
 assert(native.stock_wired);
#endif
 assert(native_action(fx)&&native.dsp_requested==5&&!native.dsp_active);cJSON_Delete(fx);
 assert(!pipe(fds));assert(native_prime_player(fds[1]));close(fds[1]);
 const char enabled[]="dsp 5\nseek 65432\npause 1\npause-confirm 1\n";
 assert(read(fds[0],commands,sizeof(commands))==(ssize_t)sizeof(enabled)-1);
 assert(!memcmp(commands,enabled,sizeof(enabled)-1));close(fds[0]);
 native.dsp_launched=5;
 decoder_event("{\"dspActive\":5,\"hxMode\":3}");
 assert(native.dsp_active==5&&native.hx_mode==3);
 decoder_event("{\"dspActive\":7,\"hxMode\":3}");
 assert(!native.dsp_active&&!native.hx_mode);
 decoder_event("{\"dspActive\":5,\"hxMode\":7}");
 assert(!native.dsp_active&&!native.hx_mode);
#endif
 native_suspend_output();native.output_deadline=now()-1;native_resume_output();assert(!native.output_resume&&native.paused&&!native.waiting&&native.elapsed==65432);
 native.waiting=true;native_suspend_output();native_close();assert(!native.output_resume&&!native.waiting&&!native.active);native.elapsed=0;native.message[0]=0;
#ifdef ZX300_RUST_LITE
 assert(!native.dsp_requested&&!native.dsp_active&&!native.hx_mode);
#endif
}
static void check_audio_reconnect(void){
 native.active=true;native.elapsed=43120;native.paused=false;native.transport_lost=true;
 int fd=open(AUDIO_HOLD,O_WRONLY|O_CREAT|O_TRUNC,0600);assert(fd>=0);close(fd);
 native_reconnect_audio();assert(native.output_resume&&native.start_seek==43120&&native.reconnect_attempt==1);
 uint64_t deadline=native.reconnect_deadline;native_resume_output();assert(native.output_resume&&!native.waiting);
 native.reconnect_after=0;native_resume_output();assert(!native.output_resume&&native.waiting&&native.elapsed==43120);
 native.transport_lost=true;native_reconnect_audio();assert(native.reconnect_attempt==2&&native.reconnect_deadline==deadline);
 native.paused=true;native.reconnect_after=0;native_resume_output();assert(native.waiting&&native.paused);
 native.reconnect_deadline=now()-1;native.transport_lost=true;native_reconnect_audio();assert(!native.output_resume&&!native.waiting&&native.paused&&native.elapsed==43120);
 snprintf(native.stream_path,sizeof(native.stream_path),NCACHE "/stream-123-9.mp3");
 native_toggle();assert(native.output_resume&&!native.paused&&!native.reconnect_deadline&&!native.reconnect_after&&!native.reconnect_attempt);
 native_close();assert(!native.reconnect_deadline&&!native.output_resume);unlink(AUDIO_HOLD);native.message[0]=0;
}
static void check_download_failure_keeps_track(void){
 native.active=true;native.heartbeat=now();native.elapsed=54321;native.ended=true;native.stream_failed=true;native.index=0;
 native.player=fork();assert(native.player>=0);if(!native.player)_exit(0);
 for(int i=0;i<100&&native.player;i++){usleep(1000);native_tick();}
 assert(!native.player&&!native.ended&&native.index==0&&native.start_seek==54321&&!native.waiting);
 native_close();native.message[0]=0;
}
static void check_download_recovery_policy(void){
 native.active=true;native.offline=false;native.offline_only=false;native.paused=false;
 native.elapsed=37656;native.volume=6;native.index=0;native.stream_failed=true;
 assert(!native_schedule_download_retry("error=audio_checksum_mismatch\ndownload_retryable=0"));
 assert(!native.download_recovering&&!native.download_attempt);
 assert(native_schedule_download_retry("transport=28\ndownload_retryable=1"));
 assert(native.download_recovering&&native.download_attempt==1&&native.start_seek==37656&&native.elapsed==37656);
 uint64_t deadline=native.download_deadline;
 native_download_recovery_tick();assert(native.download_recovering&&!native.stream.pid&&!native.waiting);
 native_toggle();assert(native.paused);native.download_retry_at=0;native_download_recovery_tick();assert(!native.stream.pid);
 native_toggle();assert(!native.paused&&native.download_deadline>=deadline);
 cJSON *stale=cJSON_Parse("{\"command\":\"seek\",\"value\":1234}");
 cJSON_AddStringToObject(stale,"arg",nstr(native_song(),"id"));
 cJSON_AddNumberToObject(stale,"queueRevision",(double)native.queue_revision+1);
 assert(!native_action(stale)&&native.start_seek==37656);cJSON_Delete(stale);
 cJSON*j=cJSON_Parse("{\"command\":\"seek\",\"value\":42000}");assert(native_action(j));cJSON_Delete(j);assert(native.start_seek==42000);
 assert(native_schedule_download_retry("download_retryable=1"));assert(native.download_attempt==2);
 assert(native_schedule_download_retry("download_retryable=1"));assert(native.download_attempt==3);
 assert(!native_schedule_download_retry("download_retryable=1"));assert(!native.download_recovering&&native.index==0&&native.volume==6&&native.elapsed==42000);
 native.download_attempt=0;native.download_deadline=now()-1;assert(!native_schedule_download_retry("download_retryable=1"));
 native_stop_audio();assert(!native.download_recovering&&!native.download_attempt&&!native.download_deadline);
 native.stream_failed=true;native.elapsed=42000;
 assert(native_schedule_download_retry("download_retryable=1"));
 native_suspend_output();
 assert(native.output_resume&&!native.download_recovering&&native.start_seek==42000);
 native_stop_audio();
 native.offline_only=true;assert(!native_schedule_download_retry("download_retryable=1"));native.offline_only=false;
 native.active=false;assert(!native_schedule_download_retry("download_retryable=1"));native.message[0]=0;
}
static void check_player_restore_deadline(void){
 int fds[2];assert(!pipe(fds));pid_t pid=fork();assert(pid>=0);
 if(!pid){close(fds[0]);signal(SIGTERM,SIG_IGN);assert(write(fds[1],"R",1)==1);usleep(500000);assert(write(fds[1],"D",1)==1);_exit(0);}
 close(fds[1]);char c;assert(read(fds[0],&c,1)==1&&c=='R');native_cancel_timeout(&pid,400);assert(pid==0);assert(read(fds[0],&c,1)==1&&c=='D');close(fds[0]);
}
static void check(int server,int port,const char*request,int status);
static void thumbnail_fixture(const char *path){
 int fd=open(path,O_WRONLY|O_CREAT|O_EXCL,0600);assert(fd>=0);
 assert(write(fd,TEST_COVER_JPEG,sizeof(TEST_COVER_JPEG)-1)==sizeof(TEST_COVER_JPEG)-1);close(fd);
}
static void check_thumbnails(int server,int port){
 char path[512];mkdir(NCACHE,0700);snprintf(path,sizeof(path),NCACHE "/456.jpg");
 thumbnail_fixture(path);
 check(server,port,"GET /capability/art/456?v=0r1 HTTP/1.1\r\n\r\n",200);
 unsigned art=native.art_revision,revision=native.revision;bool ready=native.art_ready;
 assert(!native_thumbnail("../456"));assert(!native_thumbnail(""));
 native.waiting=true;assert(!native_thumbnail("456"));native.waiting=false;
 native.jobs[4].pid=9999;assert(!native_thumbnail("456"));native.jobs[4].pid=0;
 assert(native_thumbnail("456"));assert(!strcmp(native.thumb_id,"456")&&native.thumb_revision==1);
 assert(native.art_revision==art&&native.revision==revision&&native.art_ready==ready&&native.index==0);
 assert(cJSON_GetArraySize(native.queue)==2);
 int fd=open(path,O_WRONLY|O_TRUNC);assert(fd>=0);assert(write(fd,"broken",6)==6);close(fd);
 check(server,port,"GET /capability/art/456?v=1r0 HTTP/1.1\r\n\r\n",404);
 native.stream.pid=12;assert(!native_thumbnail("456"));native.stream.pid=0;
 assert(native.thumb_revision==1);
 snprintf(path,sizeof(path),NCACHE "/789.jpg");
 thumbnail_fixture(path);
 pid_t p=fork();assert(p>=0);if(!p)_exit(0);
 native.jobs[4].pid=p;strcpy(native.jobs[4].arg,"789");native.thumb_started=native.heartbeat=now();
 for(int i=0;i<100&&native.jobs[4].pid;i++){usleep(1000);native_tick();}
 assert(!native.jobs[4].pid&&!strcmp(native.thumb_id,"789")&&native.thumb_revision==2);
 assert(native.art_revision==art&&native.revision==revision&&native.art_ready==ready);
 cJSON*s=native_state();assert(nint(s,"thumbnailRevision")==2&&!strcmp(nstr(s,"thumbnailId"),"789"));cJSON_Delete(s);
 unlink(path);unlink(NCACHE "/456.jpg");rmdir(NCACHE);
}
static void check(int server,int port,const char*request,int status){int c=socket(AF_INET,SOCK_STREAM,0);struct sockaddr_in a={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK),.sin_port=htons(port)};assert(!connect(c,(void*)&a,sizeof(a)));assert(write(c,request,strlen(request))==(ssize_t)strlen(request));cloud_accept(server,0);char out[8000]={0};assert(read(c,out,sizeof(out)-1)>0);int got=0;assert(sscanf(out,"HTTP/1.1 %d",&got)==1&&got==status);close(c);}
#ifdef ZX_STOCK_DIRECT
/* Closing the app must stop its decoder before exposing playback controls. */
static void check_wired_exit(int server,int port){
 cloud_keys_released=false;
 check(server,port,"POST /capability/action HTTP/1.1\r\nContent-Length: 19\r\n\r\n{\"command\":\"close\"}",202);
 assert(!native.active&&wired_exit.pending);
 char *full=native_status_payload(native_state());
 char *delta=native_status_payload(native_status_since(0,0));
 assert(full&&delta&&strstr(full,"\"releasePending\":true")&&strstr(delta,"\"releasePending\":true"));
 free(full);free(delta);
 assert(wired_exit_wait(1000));
 cloud_keys_released=true;assert(wired_exit_wait(1200));
 test_audio_idle=false;assert(wired_exit_wait(1400));
 test_audio_idle=true;assert(wired_exit_wait(1600));
 native.pcm4_open=true;assert(wired_exit_wait(1800));
 native.pcm4_open=false;assert(wired_exit_wait(2000));
 native.pcm4_restore_idle=true;assert(wired_exit_wait(2200));
 native.pcm4_restore_idle=false;assert(wired_exit_wait(2400));
 assert(wired_exit_wait(2549));assert(!wired_exit_wait(2550));
 full=native_status_payload(native_state());
 assert(full&&strstr(full,"\"releasePending\":false"));free(full);
 check(server,port,"POST /capability/open HTTP/1.1\r\nContent-Length: 0\r\n\r\n",202);
 assert(native.active&&!wired_exit.pending);
}
#endif
#ifdef ZX_CLOUD_DSP_PREFERENCES_H
static void post_dsp(int server,int port,char mask,int code){
 char request[192],body[64];
 int n=snprintf(body,sizeof(body),"{\"command\":\"remix-dsp\",\"arg\":\"%c\"}",mask);
 snprintf(request,sizeof(request),"POST /capability/action HTTP/1.1\r\nContent-Length: %d\r\n\r\n%s",n,body);
 check(server,port,request,code);
}
static bool option(const char *cmd,const char *arg){
 cJSON *j=cJSON_CreateObject();
 assert(cJSON_AddStringToObject(j,"command",cmd)&&cJSON_AddStringToObject(j,"arg",arg));
 bool ok=native_action(j);cJSON_Delete(j);return ok;
}
static void check_download_options(void){
 assert(native_auto_cache&&native_next_cache&&native_lyric_size==42);
 assert(!option("auto-cache","true")&&!option("next-cache","")&&!option("lyric-size","61"));
 assert(option("auto-cache","0")&&!native_auto_cache&&native_next_cache);
 assert(option("next-cache","0")&&!native_auto_cache&&!native_next_cache);
 assert(option("auto-cache","1")&&native_auto_cache&&!native_next_cache);
 assert(option("lyric-size","56"));
 native_auto_cache=false;native_next_cache=true;native_lyric_size=42;
 cloud_load_player_options();
 assert(native_auto_cache&&!native_next_cache&&native_lyric_size==56);
 uint32_t cursor=native.queue_revision;
 cJSON *state=native_status(false,false,&cursor);
 assert(cJSON_IsTrue(cJSON_GetObjectItem(state,"autoCache")));
 assert(cJSON_IsFalse(cJSON_GetObjectItem(state,"nextCache"))&&nint(state,"lyricSize")==56);
 cJSON_Delete(state);
 assert(option("next-cache","1")&&option("lyric-size","42"));
 int d=open(test_dsp_dir,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
 assert(d>=0&&!unlinkat(d,CLOUD_DOWNLOAD_FILE,0)&&!unlinkat(d,CLOUD_LYRIC_SIZE_FILE,0));
 assert(!symlinkat("unknown",d,CLOUD_DOWNLOAD_FILE));
 assert(!option("next-cache","0")&&native_next_cache&&native_auto_cache);
 assert(!unlinkat(d,CLOUD_DOWNLOAD_FILE,0)&&!close(d));
}
static void check_dsp_preferences(int server,int port){
 const char open_request[]="POST /capability/open HTTP/1.1\r\nContent-Length: 0\r\n\r\n";
 assert(!native.dsp_requested&&!dsp_load_request());
 post_dsp(server,port,'8',409);
 for(unsigned i=1;i<=8;i++){
  unsigned mask=i%8;
  post_dsp(server,port,(char)('0'+mask),202);
  assert(native.dsp_requested==mask&&dsp_load_request()==mask);
  native_close();
  assert(!native.dsp_requested&&!native.dsp_launched&&!native.dsp_active&&!native.hx_mode);
  post_dsp(server,port,'6',409);
  check(server,port,open_request,202);
  assert(native.dsp_requested==mask&&!native.dsp_launched&&!native.dsp_active&&!native.hx_mode);
 }
 post_dsp(server,port,'5',202);
 native.dsp_launched=5;
 decoder_event("{\"dspActive\":1,\"hxMode\":2}");
 post_dsp(server,port,'2',202);
 uint32_t cursor=native.queue_revision;
 for(int i=0;i<2;i++){
  cJSON *j=i?native_status(false,false,&cursor):native_state();
  assert(cJSON_IsTrue(cJSON_GetObjectItem(j,"dspPersistent")));
  assert(nint(j,"dspRequested")==2&&nint(j,"dspLaunched")==5&&nint(j,"dspActive")==1&&nint(j,"hxMode")==2);
  cJSON_Delete(j);
 }
 /* Refuse a linked target, without replacing it or changing this decoder. */
 int d=open(test_dsp_dir,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(d>=0);
 assert(!linkat(d,CLOUD_DSP_FILE,d,"other",0));
 post_dsp(server,port,'3',507);
 assert(native.dsp_requested==2&&native.dsp_launched==5&&native.dsp_active==1&&native.hx_mode==2);
 assert(!dsp_load_request()&&!unlinkat(d,"other",0)&&dsp_load_request()==2);
 assert(!unlinkat(d,CLOUD_DSP_FILE,0));
 assert(!symlinkat("unknown",d,CLOUD_DSP_FILE)&&!dsp_load_request());
 post_dsp(server,port,'7',507);
 assert(!unlinkat(d,CLOUD_DSP_FILE,0));
 int fd=openat(d,CLOUD_DSP_FILE,O_CREAT|O_EXCL|O_WRONLY,0600);
 assert(fd>=0&&write(fd,"5\nbad",5)==5&&!close(fd));
 native_close();
 check(server,port,open_request,202);
 assert(!native.dsp_requested&&!native.dsp_launched&&!native.dsp_active&&!native.hx_mode);
 post_dsp(server,port,'0',202);
 struct stat st;
 assert(!fstatat(d,CLOUD_DSP_FILE,&st,0)&&st.st_size==2&&(st.st_mode&0777)==0600);
 assert(!close(d));
}
static void cleanup_dsp_preferences(void){
 int d=open(test_dsp_dir,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);assert(d>=0);
 assert(!unlinkat(d,CLOUD_DSP_FILE,0)&&!close(d)&&!rmdir(test_dsp_dir));
}
#endif
static void check_queue_tail(void){
 native.queue=cJSON_CreateArray();
 for(int i=0;i<20;i++){
  cJSON *entry=cJSON_CreateObject();char id[12];
  snprintf(id,sizeof(id),"%d",i+1);
  assert(cJSON_AddStringToObject(entry,"id",id)&&cJSON_AddItemToArray(native.queue,entry));
 }
 native.index=19;
 cJSON *playing=native_song();
 unsigned before=native.queue_revision;
 cJSON *request=cJSON_Parse("{\"command\":\"enqueue\",\"song\":{\"id\":\"21\"}}");
 assert(native_action(request));cJSON_Delete(request);
 assert(native.queue_revision==before+1&&native.index==18&&native_song()==playing);
 assert(cJSON_GetArraySize(native.queue)==20);
 assert(!strcmp(nstr(cJSON_GetArrayItem(native.queue,19),"id"),"21"));
 cJSON_Delete(native.queue);native.queue=NULL;native.index=0;
}
static void check_status_delta(int server,int port){
 /* Compare wire size using synthetic data. A second client with no cursors
  * must always receive both strings, even while this client is up to date. */
 native.revision=12;native.lyric_revision=34;
 memset(native.result,'x',16384);native.result[16384]=0;
 memset(native.lrc,'y',8192);native.lrc[8192]=0;
 native.queue=cJSON_Parse("[{\"id\":\"123\",\"name\":\"test\",\"artist\":\"ART\",\"duration\":100000}]");
 assert(native.queue);
 size_t sizes[4]={0};
#ifdef ZX300_RUST_LITE
 uint32_t cursor=native.queue_revision;
 cJSON *fast=native_status(false,false,&cursor);
 assert(!cJSON_HasObjectItem(fast,"queue")&&!strcmp(nstr(fast,"pulseSong"),"123"));
 char *encoded=cJSON_PrintUnformatted(fast);cJSON_Delete(fast);assert(encoded);
 fast=cJSON_Parse(encoded);free(encoded);assert(fast);
 cJSON *plain=native_status_since(12,34);
 cJSON_DeleteItemFromObject(cJSON_GetObjectItem(plain,"player"),"song");
 assert(cJSON_Compare(cJSON_GetObjectItem(fast,"player"),cJSON_GetObjectItem(plain,"player"),true));
 assert(cJSON_Compare(cJSON_GetObjectItem(fast,"cache"),cJSON_GetObjectItem(plain,"cache"),true));
 cJSON_Delete(plain);cJSON_Delete(fast);
 cursor++;
 fast=native_status(false,false,&cursor);
 assert(cJSON_Compare(cJSON_GetObjectItem(fast,"queue"),native.queue,true));
 cJSON_Delete(fast);
 check(server,port,"GET /capability/pulse/12/34/0 HTTP/1.1\r\n\r\n",200);
 check(server,port,"GET /capability/pulse/12/34 HTTP/1.1\r\n\r\n",400);
 check(server,port,"GET /capability/pulse/12/34/4294967296 HTTP/1.1\r\n\r\n",400);
 check(server,port,"GET /wrong/pulse/12/34/0 HTTP/1.1\r\n\r\n",403);
#endif
 for(unsigned i=0;i<4;i++){
  cJSON *state=i?native_status_since(i==2?11:12,i==3?33:34):native_state();
  assert(nint(state,"statusDelta")==1);
  char *body=cJSON_PrintUnformatted(state);cJSON_Delete(state);assert(body);
  sizes[i]=strlen(body);
  cJSON *wire=cJSON_Parse(body);free(body);assert(wire);
  assert(nint(wire,"revision")==12&&nint(wire,"lyricRevision")==34);
  if(i==0||i==2)assert(!strcmp(nstr(wire,"result"),native.result));
  else assert(!cJSON_HasObjectItem(wire,"result"));
  if(i==0||i==3)assert(!strcmp(nstr(wire,"lyrics"),native.lrc));
  else assert(!cJSON_HasObjectItem(wire,"lyrics"));
  assert(cJSON_Compare(native.queue,cJSON_GetObjectItem(wire,"queue"),true));
  assert(cJSON_Compare(native_song(),cJSON_GetObjectItem(cJSON_GetObjectItem(wire,"player"),"song"),true));
  cJSON_Delete(wire);
 }
 assert(sizes[0]-sizes[1]>=24576&&sizes[0]-sizes[2]>=8192&&sizes[0]-sizes[3]>=16384);
 printf("status: full %zu, unchanged %zu, receipt only %zu, lyric only %zu bytes\n",
        sizes[0],sizes[1],sizes[2],sizes[3]);
 native.lrc[0]=native.result[0]=0;
 native.active=false;
 cJSON *closed=native_status_since(12,34);
 assert(cJSON_IsString(cJSON_GetObjectItem(closed,"result"))&&
        cJSON_IsString(cJSON_GetObjectItem(closed,"lyrics")));
 cJSON_Delete(closed);native.active=true;
 check(server,port,"GET /capability/status/12/34 HTTP/1.1\r\n\r\n",200);
 check(server,port,"GET /capability/status/4294967295/0 HTTP/1.1\r\n\r\n",200);
 check(server,port,"GET /capability/status/4294967296/0 HTTP/1.1\r\n\r\n",400);
 check(server,port,"GET /capability/status/-1/34 HTTP/1.1\r\n\r\n",400);
 check(server,port,"GET /capability/status/0/ HTTP/1.1\r\n\r\n",400);
 check(server,port,"GET /capability/status/0/0/1 HTTP/1.1\r\n\r\n",400);
 check(server,port,"GET /wrong/status/0/0 HTTP/1.1\r\n\r\n",403);
 check(server,port,"GET /capability/status HTTP/1.1\r\n\r\n",200);
 native.revision=native.lyric_revision=0;cJSON_Delete(native.queue);native.queue=NULL;
}
int main(void){signal(SIGPIPE,SIG_IGN);int s=socket(AF_INET,SOCK_STREAM|SOCK_NONBLOCK,0);struct sockaddr_in a={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};assert(!bind(s,(void*)&a,sizeof(a)));assert(!listen(s,8));socklen_t n=sizeof(a);getsockname(s,(void*)&a,&n);int port=ntohs(a.sin_port);
 check(s,port,"POST /wrong/open HTTP/1.1\r\nContent-Length: 0\r\n\r\n",403);
#ifdef ZX_CLOUD_DSP_PREFERENCES_H
 assert(mkdtemp(test_dsp_dir));
#endif
 check(s,port,"POST /capability/open HTTP/1.1\r\nContent-Length: 0\r\n\r\n",202);assert(native.active);
#ifdef ZX_STOCK_DIRECT
 check_wired_exit(s,port);
#endif
#ifdef ZX_CLOUD_DSP_PREFERENCES_H
 check_download_options();
 check_dsp_preferences(s,port);
#endif
 check_status_delta(s,port);
 check_queue_tail();
 check_daily();
 check_forget_phone();
 assert(strstr(native_job_error("scan","bluetooth_scan_failed"),"手机"));
 assert(!strstr(native_job_error("scan","bluetooth_scan_failed"),"耳机"));
 assert(strstr(native_job_error("scan-headphones","bluetooth_scan_failed"),"耳机"));
 assert(strstr(native_job_error("scan","radio_properties_unavailable"),"控制器"));
 assert(!strstr(native_job_error("connect","bluetooth_scan_failed"),"耳机"));
 assert(!strcmp(native_job_error("scan","sony_audio_active"),native_error("sony_audio_active")));
 check(s,port,"GET /capability/status HTTP/1.1\r\n\r\n",200);
 native_qr("login-test");int login_size=native.qr_size;char login_bits[sizeof(native.qr_bits)];strcpy(login_bits,native.qr_bits);
 check(s,port,"GET /capability/project-qr/kai-wu-cortex/zx300-remix HTTP/1.1\r\n\r\n",200);
 check(s,port,"GET /capability/project-qr/../private HTTP/1.1\r\n\r\n",400);
 check(s,port,"GET /capability/project-qr/user/repo/path HTTP/1.1\r\n\r\n",400);
 assert(login_size>0&&native.qr_size==login_size&&!strcmp(login_bits,native.qr_bits));native.qr_size=0;native.qr_bits[0]=0;
 check(s,port,"POST /capability/action HTTP/1.1\r\nContent-Length: 999999\r\n\r\n",400);
 check(s,port,"POST /capability/action HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n",400);
 check(s,port,"POST /capability/action HTTP/1.1\r\nContent-Length: 2\r\n\r\n{}",409);
 cJSON*j=cJSON_Parse("{\"command\":\"play\",\"index\":0,\"queue\":[{\"id\":\"../x\"}]}");assert(!native_action(j));cJSON_Delete(j);
 j=cJSON_Parse("{\"command\":\"volume\",\"value\":121}");assert(!native_action(j));cJSON_Delete(j);
 /* Reconnect/retry fixtures seek as far as 65 seconds. Keep those positions
  * inside a real track; the dedicated quality test checks end clamping. */
 native.queue=cJSON_Parse("[{\"id\":\"123\",\"name\":\"中文\",\"artist\":\"test\",\"duration\":120000}]");
 j=cJSON_Parse("{\"command\":\"enqueue\",\"song\":{\"id\":\"456\",\"name\":\"下一首\",\"artist\":\"test\",\"duration\":180000}}");assert(native_action(j));assert(cJSON_GetArraySize(native.queue)==2);cJSON_Delete(j);
 native.volume=31;native_key(115,0x10000);native_key(115,0x10000);
 assert(native.volume==32);
 int volume=native.volume;native_key(115,0);native_key(35,1);native_key(114,1);assert(native.volume==volume);native_key(114,0);native_key(35,0);
 check_bluetooth_gate();check_output_resume();
#ifdef ZX_CLOUD_DSP_PREFERENCES_H
 cleanup_dsp_preferences();
#endif
 native.active=true;check_audio_reconnect();native.active=true;check_download_failure_keeps_track();native.active=true;check_download_recovery_policy();native.active=true;check_player_restore_deadline();check_thumbnails(s,port);native.heartbeat=now()-21000;native_tick();assert(!native.active);cJSON_Delete(native.queue);close(s);puts("native API: auth, framing, command validation, queue, isolated thumbnails and lease passed");return 0;}
