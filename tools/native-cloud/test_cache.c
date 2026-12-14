#define main previous_test_main
/* Run in a fresh temp directory with the same tagged library layout as
 * shipping NetEase. Only the legacy-import fixture uses a private .mp3. */
#define NROOT "./session"
#define NCACHE NROOT "/audio"
#define NETEASE_MUSIC_ROOT "./MUSIC"
#define AUDIO_HOLD NROOT "/test-sony-audio"
#define PAN_AUDIO_MODE NROOT "/test-pan-audio"
#define TEST_MP3 "\xff\xfb\x90\x64test"
#define CACHE_MD5_PROGRAM "/usr/bin/md5sum"
#include "test_service.c"
#undef main
static void write_file(const char*p,const char*s){FILE*f=fopen(p,"w");assert(f);assert(fputs(s,f)>=0);assert(!fclose(f));}
static cJSON*song(const char*id){cJSON*j=cJSON_CreateObject();cJSON_AddStringToObject(j,"id",id);cJSON_AddStringToObject(j,"name","离线测试");cJSON_AddStringToObject(j,"artist","歌手");cJSON_AddNumberToObject(j,"duration",123000);return j;}
static void complete(const char*id){cJSON*j=song(id);int fd=open(NROOT "/source",O_RDONLY);assert(fd>=0);assert(cache_commit(fd,j,8));close(fd);cJSON_Delete(j);}
static void wait_cache_job(void){for(int i=0;i<200&&native.jobs[0].pid;i++){native_tick();usleep(10000);}assert(!native.jobs[0].pid);}
int main(void){
 signal(SIGPIPE,SIG_IGN);assert(!mkdir(NROOT,0700)&&!mkdir(NCACHE,0700));assert(cache_directory());assert(!cache_clear_directory(OFFLINE,true));assert(!cache_clear_directory(NCACHE,false));
 write_file(NROOT "/source",TEST_MP3);complete("123");char path[512];assert(cache_ready("123",path,sizeof(path)));assert(!cache_ready("../123",path,sizeof(path)));
 cJSON*j=catalog_build();assert(nint(j,"total")==1);assert(nint(j,"bytes")>8);
 char route[80];snprintf(route,sizeof(route),"%s/0",nstr(j,"catalog"));
 char *raw=catalog_get(route);assert(raw);cJSON *page=cJSON_Parse(raw);free(raw);
 assert(!strcmp(nstr(cJSON_GetArrayItem(cJSON_GetObjectItem(page,"items"),0),"name"),"离线测试"));
 cJSON_Delete(j);cJSON_Delete(page);
 /* Complete sidecar, exact file size and metadata are all required. */
 char saved[320];native_read(OFFLINE "/123.mp3.state",saved,sizeof(saved));assert(strstr(saved,"\nRX2\n"));
 write_file(OFFLINE "/123.mp3.state","1 3 0\n");assert(!cache_ready("123",path,sizeof(path)));
 write_file(OFFLINE "/123.mp3.state","3 3 1\n");write_file(OFFLINE "/123.mp3","ab");
 assert(!cache_ready("123",path,sizeof(path)));assert(!unlink(OFFLINE "/123.mp3"));
 write_file(OFFLINE "/123.mp3.state",saved);assert(cache_ready("123",path,sizeof(path)));
 /* Snapshotting an open fd survives immediate stream cleanup. */
 write_file(NCACHE "/stream-321-12.mp3",TEST_MP3);write_file(NCACHE "/stream-321-12.mp3.state","8 8 1\n");cJSON*snap=song("321");native_save_audio(NCACHE "/stream-321-12.mp3",snap,0);assert(cache_saves[0].pid>0);char temp[512]=NCACHE "/stream-321-12.mp3";native_remove_stream(temp);int status;assert(waitpid(cache_saves[0].pid,&status,0)>0&&WIFEXITED(status)&&!WEXITSTATUS(status));cache_saves[0].pid=0;assert(cache_ready("321",path,sizeof(path)));cJSON_Delete(snap);
 write_file(NCACHE "/stream-654-12.mp3","abc");write_file(NCACHE "/stream-654-12.mp3.state","1 3 0\n");snap=song("654");native_save_audio(NCACHE "/stream-654-12.mp3",snap,0);assert(!cache_saves[0].pid&&!cache_ready("654",path,sizeof(path)));cJSON_Delete(snap);
 /* Legacy checksum import rejects bad checksums and restores saved names. */
 write_file(NCACHE "/456.mp3",TEST_MP3);write_file(NCACHE "/456.md5","69b30bfab50c0f324e9a3801c45a6403");write_file(NCACHE "/456.json","{\"name\":\"旧缓存\",\"artists\":[{\"name\":\"原歌手\"}],\"duration\":5000}");
 write_file(NCACHE "/789.mp3",TEST_MP3);write_file(NCACHE "/789.md5","00000000000000000000000000000000");cache_import_legacy();assert(cache_ready("456",path,sizeof(path)));assert(!cache_ready("789",path,sizeof(path)));j=cache_metadata("456");assert(!strcmp(nstr(j,"name"),"旧缓存"));cJSON_Delete(j);
 /* No network worker for local playback, and exit must preserve cached audio. */
 native.active=true;native.heartbeat=now();j=cJSON_Parse("{\"command\":\"play\",\"offline\":true,\"queue\":[{\"id\":\"123\",\"name\":\"test\",\"artist\":\"test\",\"duration\":10}],\"index\":0}");assert(native_action(j));cJSON_Delete(j);assert(native.offline&&native.waiting&&!native.stream.pid);for(int i=0;i<5;i++)assert(!native.jobs[i].pid);native_close();assert(cache_ready("123",path,sizeof(path)));
 native.active=true;native.offline_only=true;cJSON_Delete(native.queue);native.queue=cJSON_Parse("[{\"id\":\"999\"}]");native_play(0);assert(!native.waiting&&!native.stream.pid&&native.stream_failed);for(int i=0;i<5;i++)assert(!native.jobs[i].pid);
 /* Concurrent completed copies share one atomic catalog entry. */
 pid_t writers[2];for(int i=0;i<2;i++){writers[i]=fork();assert(writers[i]>=0);if(!writers[i]){complete("911");_exit(0);}}for(int i=0;i<2;i++){int s;assert(waitpid(writers[i],&s,0)>0&&WIFEXITED(s)&&!WEXITSTATUS(s));}assert(cache_ready("911",path,sizeof(path)));
 /* One scan, no page in status. Start beyond row 20 without sending
  * metadata through the action request, then cross both window edges. */
 for(int i=1000;i<1022;i++){char id[24];snprintf(id,sizeof(id),"%d",i);complete(id);}
 j=cJSON_Parse("{\"command\":\"cached\",\"arg\":\"0\"}");assert(native_action(j));cJSON_Delete(j);
 wait_cache_job();cJSON *summary=cJSON_Parse(native.result);assert(summary&&nint(summary,"total")==26);
 assert(!cJSON_GetObjectItem(summary,"items")&&strlen(native.result)<256);
 snprintf(route,sizeof(route),"%s/0",nstr(summary,"catalog"));
 raw=catalog_get(route);assert(raw);page=cJSON_Parse(raw);free(raw);
 cJSON *list=cJSON_GetObjectItem(page,"items");assert(cJSON_GetArraySize(list)==26);
 j=cJSON_Parse("{\"command\":\"play\",\"offline\":true,\"index\":23,\"arg\":\"999999\"}");
 cJSON_AddStringToObject(j,"catalog",nstr(summary,"catalog"));assert(!native_action(j));
 cJSON_ReplaceItemInObject(j,"arg",cJSON_CreateString(nstr(cJSON_GetArrayItem(list,23),"id")));
 assert(native_action(j));cJSON_Delete(j);
 assert(native.offline&&native.waiting&&!native.stream.pid);
 for(int i=23;i>=0;i--){
  assert(!strcmp(nstr(native_song(),"id"),nstr(cJSON_GetArrayItem(list,i),"id")));
  native_key(105,1);native_key(105,0);
 }
 j=cJSON_Parse("{\"command\":\"next\"}");
 for(int i=0;i<26;i++){
  assert(!strcmp(nstr(native_song(),"id"),nstr(cJSON_GetArrayItem(list,i),"id")));
  assert(cJSON_GetArraySize(native.queue)<=7&&native_action(j));
 }
 cJSON_Delete(j);cJSON_Delete(page);cJSON_Delete(summary);
 j=native_state();cJSON *player=cJSON_GetObjectItem(j,"player");
 assert(nint(player,"catalogTotal")==26&&nint(player,"catalogIndex")==25);
 cJSON_Delete(j);
 /* Cleanup never follows symlinks, or deletes account/art/lyrics/unrelated files. */
 write_file(NROOT "/keep","private");unlink(NCACHE "/777.mp3");assert(!symlink(NROOT "/keep",NCACHE "/777.mp3"));write_file(NCACHE "/123.jpg","cover");write_file(NCACHE "/123.lrc","lyrics");write_file(NCACHE "/account.json","account");write_file(NCACHE "/unknown.txt","keep");write_file(NCACHE "/stream-123-45.mp3","partial");
 j=cJSON_Parse("{\"command\":\"clear-cache\"}");assert(!native_action(j));cJSON_Delete(j);assert(cache_ready("123",path,sizeof(path)));
 j=cJSON_Parse("{\"command\":\"clear-cache\",\"confirm\":true}");assert(native_action(j));cJSON_Delete(j);wait_cache_job();assert(!native.queue&&!native.clearing);assert(cache_ready("123",path,sizeof(path)));assert(access(NCACHE "/stream-123-45.mp3",F_OK));assert(!access(NCACHE "/account.json",F_OK)&&!access(NCACHE "/123.jpg",F_OK)&&!access(NCACHE "/123.lrc",F_OK)&&!access(NROOT "/keep",F_OK));
 puts("offline cache: persistence, corruption rejection, legacy MD5, full-library offline queue and scoped cleanup passed");return 0;
}
