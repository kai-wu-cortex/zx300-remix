/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include "cJSON.h"
#ifdef _WIN32
#include <windows.h>
static int replace_file(const char*a,const char*b){return MoveFileExA(a,b,MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)?0:-1;}
#define rename replace_file
#endif
#define MUSIC_PLUS_STORE "music-plus-test.json"
static const char*nstr(const cJSON*j,const char*k){cJSON*v=cJSON_GetObjectItemCaseSensitive(j,k);return cJSON_IsString(v)?v->valuestring:"";}
static int nint(cJSON*j,const char*k){return (int)cJSON_GetNumberValue(cJSON_GetObjectItem(j,k));}
static bool native_id(const char*s){return strlen(s)>0&&strlen(s)<=18&&strspn(s,"0123456789")==strlen(s);}
static bool cache_write(const char*p,const char*s){FILE*f=fopen(p,"wb");if(!f)return false;bool ok=fwrite(s,1,strlen(s),f)==strlen(s);if(fclose(f))ok=false;return ok;}
#include "library.h"
int main(void){
 assert(plus_enabled());
 cJSON*guard=cJSON_Parse("{\"source\":\"apple\",\"id\":\"42\"}");assert(!plus_playable(guard));
 cJSON_ReplaceItemInObject(guard,"source",cJSON_CreateString("netease"));assert(plus_playable(guard));
 cJSON_AddBoolToObject(guard,"playable",false);assert(!plus_playable(guard));cJSON_Delete(guard);
 cJSON*s=cJSON_Parse("{\"source\":\"netease\",\"id\":\"42\",\"name\":\"Song\",\"artist\":\"Artist\",\"duration\":123}");
 assert(plus_favorite(s,true)&&plus_liked("42"));assert(plus_favorite(s,true));
 cJSON*j=plus_read();assert(cJSON_GetArraySize(cJSON_GetObjectItem(j,"favorites"))==1);
 cJSON_ReplaceItemInObject(j,"netease",cJSON_CreateBool(false));assert(plus_write(j));cJSON_Delete(j);assert(!plus_enabled());
 cJSON_ReplaceItemInObject(s,"source",cJSON_CreateString("qq"));assert(!plus_favorite(s,true));
 cJSON_ReplaceItemInObject(s,"source",cJSON_CreateString("netease"));assert(plus_favorite(s,false)&&!plus_liked("42"));cJSON_Delete(s);
 assert(cache_write(MUSIC_PLUS_STORE,"broken json"));assert(!plus_read());assert(!plus_enabled());
 puts("PASS: durable likes, deduplication, source identity, selection and corrupt-store rejection");return 0;
}
