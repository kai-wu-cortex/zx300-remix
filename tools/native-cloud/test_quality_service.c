static char test_quality_path[160];
#define CLOUD_QUALITY_FILE test_quality_path
#define main existing_service_main
#include "test_service.c"
#undef main
int main(void){
 snprintf(test_quality_path,sizeof(test_quality_path),"/tmp/zx-quality-test-%ld",(long)getpid());unlink(test_quality_path);
 assert(native_prefetch_due(210000,240000));assert(!native_prefetch_due(200000,240000));
 assert(native_prefetch_buffered(1,100,100,210000,240000));
 assert(native_prefetch_buffered(0,9500000,10000000,210000,240000));
 assert(!native_prefetch_buffered(0,8800000,10000000,210000,240000));
 assert(!native_prefetch_buffered(-1,10000000,10000000,210000,240000));
 int result=existing_service_main();assert(!result);native.queue=NULL;native.active=true;
 assert(!strcmp(native_quality(),"default"));
 for(unsigned i=0;i<9;i++){
  cJSON*j=cJSON_CreateObject();cJSON_AddStringToObject(j,"command","quality");cJSON_AddStringToObject(j,"arg",cloud_quality_levels[i]);
  assert(native_action(j));cJSON_Delete(j);assert(!strcmp(native_quality(),cloud_quality_levels[i]));
  cJSON*s=native_state();assert(!strcmp(nstr(s,"quality"),cloud_quality_levels[i]));cJSON_Delete(s);
 }
 cJSON*j=cJSON_Parse("{\"command\":\"quality\",\"arg\":\"../hires\"}");assert(!native_action(j));cJSON_Delete(j);assert(!strcmp(native_quality(),"vivid"));
 assert(cache_write(test_quality_path,"invalid"));assert(!strcmp(native_quality(),"default"));unlink(test_quality_path);
 native.queue=cJSON_Parse("[{\"id\":\"123\",\"duration\":240000}]");native.index=0;native.waiting=true;native.paused=true;native.tail_ready=true;
 j=cJSON_Parse("{\"command\":\"seek\",\"value\":300000}");assert(native_action(j));cJSON_Delete(j);
 assert(native.start_seek==240000&&native.elapsed==240000&&native.paused&&!native.tail_ready);
 cJSON_Delete(native.queue);native.queue=NULL;puts("quality persistence, seek clamp and paused state passed");return 0;
}
