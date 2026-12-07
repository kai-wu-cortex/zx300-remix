#define main previous_test_main
#define NROOT "/tmp/zx300-offline-cache-test"
#define NCACHE "/tmp/zx300-offline-cache-test/audio"
#define CACHE_MD5_PROGRAM "/usr/bin/md5sum"
#include "test_service.c"
#undef main
static void write_file(const char*p,const char*s){FILE*f=fopen(p,"w");assert(f);assert(fputs(s,f)>=0);assert(!fclose(f));}
static cJSON*song(const char*id){cJSON*j=cJSON_CreateObject();cJSON_AddStringToObject(j,"id",id);cJSON_AddStringToObject(j,"name","离线测试");cJSON_AddStringToObject(j,"artist","歌手");cJSON_AddNumberToObject(j,"duration",123000);return j;}
static void complete(const char*id){cJSON*j=song(id);int fd=open(NROOT "/source",O_RDONLY);assert(fd>=0);assert(cache_commit(fd,j,3));close(fd);cJSON_Delete(j);}
static void wait_cache_job(void){for(int i=0;i<200&&native.jobs[0].pid;i++){native_tick();usleep(10000);}assert(!native.jobs[0].pid);}
int main(void){
 signal(SIGPIPE,SIG_IGN);mkdir(NROOT,0700);mkdir(NCACHE,0700);assert(cache_directory());assert(!cache_clear_directory(OFFLINE,true));assert(!cache_clear_directory(NCACHE,false));
 write_file(NROOT "/source","abc");complete("123");char path[512];assert(cache_ready("123",path,sizeof(path)));assert(!cache_ready("../123",path,sizeof(path)));
 cJSON*j=cache_catalog(0);assert(nint(j,"total")==1);assert(nint(j,"bytes")==3);assert(!strcmp(nstr(cJSON_GetArrayItem(cJSON_GetObjectItem(j,"items"),0),"name"),"离线测试"));cJSON_Delete(j);
 /* Complete sidecar, exact file size and metadata are all required. */
 write_file(OFFLINE "/123.mp3.state","1 3 0\n");assert(!cache_ready("123",path,sizeof(path)));write_file(OFFLINE "/123.mp3.state","3 3 1\n");
 write_file(OFFLINE "/123.mp3","ab");assert(!cache_ready("123",path,sizeof(path)));write_file(OFFLINE "/123.mp3","abc");
 /* Snapshotting an open fd survives immediate stream cleanup. */
 write_file(NCACHE "/stream-321-12.mp3","abc");write_file(NCACHE "/stream-321-12.mp3.state","3 3 1\n");cJSON*snap=song("321");native_save_audio(NCACHE "/stream-321-12.mp3",snap,0);assert(cache_saves[0].pid>0);char temp[512]=NCACHE "/stream-321-12.mp3";native_remove_stream(temp);int status;assert(waitpid(cache_saves[0].pid,&status,0)>0&&WIFEXITED(status)&&!WEXITSTATUS(status));cache_saves[0].pid=0;assert(cache_ready("321",path,sizeof(path)));cJSON_Delete(snap);
 write_file(NCACHE "/stream-654-12.mp3","abc");write_file(NCACHE "/stream-654-12.mp3.state","1 3 0\n");snap=song("654");native_save_audio(NCACHE "/stream-654-12.mp3",snap,0);assert(!cache_saves[0].pid&&!cache_ready("654",path,sizeof(path)));cJSON_Delete(snap);
 /* Legacy checksum import rejects bad checksums and restores saved names. */
 write_file(NCACHE "/456.mp3","abc");write_file(NCACHE "/456.md5","900150983cd24fb0d6963f7d28e17f72");write_file(NCACHE "/456.json","{\"name\":\"旧缓存\",\"artists\":[{\"name\":\"原歌手\"}],\"duration\":5000}");
 write_file(NCACHE "/789.mp3","abc");write_file(NCACHE "/789.md5","00000000000000000000000000000000");cache_import_legacy();assert(cache_ready("456",path,sizeof(path)));assert(!cache_ready("789",path,sizeof(path)));j=cache_metadata("456");assert(!strcmp(nstr(j,"name"),"旧缓存"));cJSON_Delete(j);
 /* No network worker for local playback, and exit must preserve cached audio. */
 native.active=true;native.heartbeat=now();j=cJSON_Parse("{\"command\":\"play\",\"offline\":true,\"queue\":[{\"id\":\"123\",\"name\":\"test\",\"artist\":\"test\",\"duration\":10}],\"index\":0}");assert(native_action(j));cJSON_Delete(j);assert(native.offline&&native.waiting&&!native.stream.pid);for(int i=0;i<5;i++)assert(!native.jobs[i].pid);native_close();assert(cache_ready("123",path,sizeof(path)));
 native.active=true;native.offline_only=true;cJSON_Delete(native.queue);native.queue=cJSON_Parse("[{\"id\":\"999\"}]");native_play(0);assert(!native.waiting&&!native.stream.pid&&native.stream_failed);for(int i=0;i<5;i++)assert(!native.jobs[i].pid);
 /* Concurrent completed copies share one atomic catalog entry. */
 pid_t writers[2];for(int i=0;i<2;i++){writers[i]=fork();assert(writers[i]>=0);if(!writers[i]){complete("911");_exit(0);}}for(int i=0;i<2;i++){int s;assert(waitpid(writers[i],&s,0)>0&&WIFEXITED(s)&&!WEXITSTATUS(s));}assert(cache_ready("911",path,sizeof(path)));
 /* Listing is paginated and reports total storage. */
 for(int i=1000;i<1022;i++){char id[24];snprintf(id,sizeof(id),"%d",i);complete(id);}j=cache_catalog(20);assert(nint(j,"total")==26&&cJSON_GetArraySize(cJSON_GetObjectItem(j,"items"))==6);cJSON_Delete(j);
 /* Cleanup never follows symlinks, or deletes account/art/lyrics/unrelated files. */
 write_file(NROOT "/keep","private");unlink(NCACHE "/777.mp3");assert(!symlink(NROOT "/keep",NCACHE "/777.mp3"));write_file(NCACHE "/123.jpg","cover");write_file(NCACHE "/123.lrc","lyrics");write_file(NCACHE "/account.json","account");write_file(NCACHE "/unknown.txt","keep");write_file(NCACHE "/stream-123-45.mp3","partial");
 j=cJSON_Parse("{\"command\":\"clear-cache\"}");assert(!native_action(j));cJSON_Delete(j);assert(cache_ready("123",path,sizeof(path)));
 j=cJSON_Parse("{\"command\":\"clear-cache\",\"confirm\":true}");assert(native_action(j));cJSON_Delete(j);wait_cache_job();assert(!native.queue&&!native.clearing);assert(!cache_ready("123",path,sizeof(path)));assert(access(NCACHE "/stream-123-45.mp3",F_OK));assert(!access(NCACHE "/account.json",F_OK)&&!access(NCACHE "/123.jpg",F_OK)&&!access(NCACHE "/123.lrc",F_OK)&&!access(NROOT "/keep",F_OK));
 puts("offline cache: verified complete persistence, corruption rejection, legacy MD5 import, offline playback without network, pagination, confirmed scoped cleanup: passed");return 0;
}
