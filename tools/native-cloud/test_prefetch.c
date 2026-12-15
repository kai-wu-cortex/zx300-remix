#define main existing_api_test_main
#define NROOT "/tmp/zx300-r32-test"
#define NCACHE "/tmp/zx300-r32-test/cache"
#include "test_service.c"
#undef main
static void fixture(const char *path,unsigned received,unsigned total,int status){
 FILE*f=fopen(path,"w");assert(f);assert(!ftruncate(fileno(f),total));fclose(f);
 char side[600];snprintf(side,sizeof(side),"%s.state",path);f=fopen(side,"w");assert(f);fprintf(f,"%u %u %d\n",received,total,status);fclose(f);
}
static void reset_offline(void){for(int i=0;i<2;i++)if(cache_saves[i].pid){int s;waitpid(cache_saves[i].pid,&s,0);cache_saves[i].pid=0;cache_saves[i].path[0]=0;}cache_clear_directory(OFFLINE,true);}
int main(void){
 signal(SIGPIPE,SIG_IGN);mkdir(NROOT,0700);mkdir(NCACHE,0700);reset_offline();
 assert(!native_prefetch_due(89999,120000));assert(native_prefetch_due(90000,120000));
 assert(!native_prefetch_due(14000,20000));assert(native_prefetch_due(15000,20000));assert(!native_prefetch_due(20000,20000));assert(!native_prefetch_due(1,0));
 unsigned r=0,t=0;char current[512]=NCACHE "/stream-123-101.mp3",next[512]=NCACHE "/stream-456-102.mp3";
 fixture(current,4096,1000000,0);assert(native_stream_progress(current,&r,&t)==0&&r==4096&&t==1000000);
 fixture(current,1000001,1000000,0);assert(native_stream_progress(current,&r,&t)==-2);
 fixture(current,1000000,1000000,1);fixture(next,1000000,1000000,1);
 native.queue=cJSON_Parse("[{\"id\":\"123\",\"duration\":120000},{\"id\":\"456\",\"duration\":120000}]");native.active=true;
 strcpy(native.stream_path,current);strcpy(native.prefetch_path,next);strcpy(native.prefetch_id,"456");strcpy(native.prefetch.arg,"456");
 strcpy(native.prefetch.out,NROOT "/prefetch.out");native.prefetch_received=native.prefetch_total=1000000;native.prefetch_status=1;
#ifdef ZX300_RUST_LITE
 /* Pressure defers periodic copies. A published complete track remains
  * available even while the producer is still finishing up. */
 rust_mem_state=ZX_PRESSURE_LOW;rust_mem_at=now();
 native_save_tick();assert(!cache_saves[0].pid&&!cache_saves[1].pid);
 pid_t finishing=fork();assert(finishing>=0);if(!finishing){for(;;)pause();}
 native.prefetch.pid=finishing;native_prefetch_tick();
 assert(native.prefetch.pid==finishing&&native.prefetch_status==1&&access(next,F_OK)==0);
 native_cancel(&native.prefetch.pid);
#endif
 cJSON*state=native_state(),*cache=cJSON_GetObjectItem(state,"cache");assert(!strcmp(nstr(cache,"target"),"next")&&nint(cache,"percent")==100);cJSON_Delete(state);
 native_play(1);assert(native.index==1&&native.waiting&&!native.stream.pid);assert(!strcmp(native.stream_path,next));assert(access(current,F_OK)!=0&&access(next,F_OK)==0);assert(!*native.prefetch_id);
 native_close();reset_offline();assert(access(next,F_OK)!=0);cJSON_Delete(native.queue);native.queue=NULL;
 /* An in-flight producer must survive handoff (manual Next before 100%). */
 native.queue=cJSON_Parse("[{\"id\":\"123\"},{\"id\":\"456\"}]");native.index=0;native.active=true;
#ifdef ZX300_RUST_LITE
 /* Before manual handoff an incomplete background download can yield. */
 fixture(next,70000,1000000,0);strcpy(native.prefetch_path,next);strcpy(native.prefetch_id,"456");
 pid_t partial=fork();assert(partial>=0);if(!partial){for(;;)pause();}
 native.prefetch.pid=partial;rust_mem_state=ZX_PRESSURE_LOW;rust_mem_at=now();
 native_prefetch_tick();
 assert(!native.prefetch.pid&&!*native.prefetch_id&&access(next,F_OK)!=0);
 assert(kill(partial,0)<0&&errno==ESRCH);
#endif
 fixture(next,70000,1000000,0);strcpy(native.prefetch_path,next);strcpy(native.prefetch_id,"456");strcpy(native.prefetch.arg,"456");
 pid_t producer=fork();assert(producer>=0);if(!producer){for(;;)pause();}
 native.prefetch.pid=producer;native.prefetch_failed=false;
 native_play(1);assert(native.stream.pid==producer&&native.waiting&&kill(producer,0)==0);assert(!strcmp(native.stream_path,next));
 /* Even a prefetched stream must not start competing API workers before
  * initial playback, including a cover retry sent by the UI during handoff. */
 assert(native_companion_art_pending());
 assert(!native_art_start());native_companion_tick();
 for(int i=1;i<=3;i++)assert(!native.jobs[i].pid);
 native_close();reset_offline();assert(kill(producer,0)<0&&errno==ESRCH);assert(access(next,F_OK)!=0);cJSON_Delete(native.queue);native.queue=NULL;
 /* A failed sidecar cannot be promoted even before its producer exits. */
 native.queue=cJSON_Parse("[{\"id\":\"123\"},{\"id\":\"456\"}]");native.index=0;native.active=true;
 fixture(next,0,1000000,-1);strcpy(native.prefetch_path,next);strcpy(native.prefetch_id,"456");native.prefetch_failed=false;
 producer=fork();assert(producer>=0);if(!producer){for(;;)pause();}native.prefetch.pid=producer;
 native_play(1);assert(strcmp(native.stream_path,next));assert(access(next,F_OK)!=0);assert(kill(producer,0)<0&&errno==ESRCH);
 native_close();reset_offline();cJSON_Delete(native.queue);native.queue=NULL;
 /* A replaced queue must never consume a different track's prefetched file. */
 native.queue=cJSON_Parse("[{\"id\":\"123\"},{\"id\":\"789\"}]");native.index=0;strcpy(native.prefetch_id,"456");strcpy(native.prefetch_path,next);fixture(next,100,200,0);
 native_prefetch_tick();assert(!*native.prefetch_id&&access(next,F_OK)!=0);cJSON_Delete(native.queue);native.queue=NULL;
 puts("prefetch: boundaries, sparse counters, completed-stream promotion, cleanup and queue invalidation passed");return 0;
}
