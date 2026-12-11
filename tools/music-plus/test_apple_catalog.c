#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "apple_catalog.h"
int main(void){
 const char*body="{\"results\":{\"songs\":{\"data\":[{\"id\":\"42\",\"type\":\"songs\",\"attributes\":{\"name\":\"Song\",\"artistName\":\"Artist\",\"durationInMillis\":180000,\"previews\":[{\"url\":\"https://audio.example/preview.m4a\"}]}},{\"id\":\"42\",\"type\":\"songs\",\"attributes\":{\"name\":\"duplicate\"}},{\"id\":\"../7\",\"type\":\"songs\",\"attributes\":{\"name\":\"bad\"}}]}}}";
 cJSON*r=apple_parse(body,strlen(body),"cn"),*a=cJSON_GetObjectItem(r,"items"),*s=cJSON_GetArrayItem(a,0);
 assert(!strcmp(apple_text(r,"status"),"ok"));assert(cJSON_GetArraySize(a)==1);assert(!strcmp(apple_text(s,"key"),"apple:cn:42"));
 assert(cJSON_IsFalse(cJSON_GetObjectItem(s,"playable")));assert(cJSON_IsTrue(cJSON_GetObjectItem(s,"previewAvailable")));assert(!cJSON_GetObjectItem(s,"url"));assert(cJSON_GetNumberValue(cJSON_GetObjectItem(s,"duration"))==180000);cJSON_Delete(r);
 r=apple_parse("{}",2,"cn");assert(!strcmp(apple_text(r,"status"),"invalid_response"));cJSON_Delete(r);
 r=apple_parse("{\"results\":{}}",14,"cn");assert(!strcmp(apple_text(r,"status"),"ok"));assert(cJSON_GetArraySize(cJSON_GetObjectItem(r,"items"))==0);cJSON_Delete(r);
 assert(!apple_store("cn/../us")&&!apple_store("CN")&&apple_store("us"));
 r=apple_parse(body,strlen(body),"us");assert(!strcmp(apple_text(cJSON_GetArrayItem(cJSON_GetObjectItem(r,"items"),0),"key"),"apple:us:42"));cJSON_Delete(r);
 puts("PASS: Apple identity/storefront, duplicates, invalid IDs, empty results, malformed response and preview/full separation");return 0;
}
