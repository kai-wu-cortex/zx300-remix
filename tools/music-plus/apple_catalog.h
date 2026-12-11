/* SPDX-License-Identifier: MIT. Official catalogue metadata, not a playback grant. */
#include <math.h>
static const char *apple_text(const cJSON*j,const char*k){const cJSON*v=cJSON_GetObjectItemCaseSensitive(j,k);return cJSON_IsString(v)?v->valuestring:"";}
static bool apple_id(const char*s){size_t n=strlen(s);return n&&n<=18&&strspn(s,"0123456789")==n;}
static bool apple_store(const char*s){return strlen(s)==2&&s[0]>='a'&&s[0]<='z'&&s[1]>='a'&&s[1]<='z';}
static cJSON *apple_result(const char*state){cJSON*r=cJSON_CreateObject();cJSON_AddStringToObject(r,"source","apple");cJSON_AddStringToObject(r,"status",state);cJSON_AddBoolToObject(r,"fullPlayback",false);cJSON_AddBoolToObject(r,"previewPlayback",false);cJSON_AddArrayToObject(r,"items");return r;}
static cJSON *apple_parse(const char*body,size_t length,const char*store){
 if(!apple_store(store)||length>524288)return apple_result("invalid_response");
 cJSON*root=cJSON_ParseWithLength(body,length);cJSON*results=cJSON_GetObjectItemCaseSensitive(root,"results");cJSON*songs=cJSON_GetObjectItemCaseSensitive(results,"songs"),*data=cJSON_GetObjectItemCaseSensitive(songs,"data");
 if(!cJSON_IsObject(root)||!cJSON_IsObject(results)||(!cJSON_IsArray(data)&&songs)){cJSON_Delete(root);return apple_result("invalid_response");}
 cJSON*r=apple_result("ok"),*items=cJSON_GetObjectItem(r,"items");
 for(int i=0;i<cJSON_GetArraySize(data)&&cJSON_GetArraySize(items)<20;i++){
  cJSON*s=cJSON_GetArrayItem(data,i),*a=cJSON_GetObjectItemCaseSensitive(s,"attributes");const char*id=apple_text(s,"id"),*name=apple_text(a,"name"),*artist=apple_text(a,"artistName");
  if(strcmp(apple_text(s,"type"),"songs")||!apple_id(id)||!*name||strlen(name)>512||strlen(artist)>512)continue;
  char key[48];snprintf(key,sizeof(key),"apple:%s:%s",store,id);bool duplicate=false;for(int k=0;k<cJSON_GetArraySize(items);k++)if(!strcmp(apple_text(cJSON_GetArrayItem(items,k),"key"),key))duplicate=true;if(duplicate)continue;
  cJSON*t=cJSON_CreateObject();cJSON_AddStringToObject(t,"source","apple");cJSON_AddStringToObject(t,"id",id);cJSON_AddStringToObject(t,"key",key);cJSON_AddStringToObject(t,"storefront",store);cJSON_AddStringToObject(t,"name",name);cJSON_AddStringToObject(t,"artist",artist);
  double duration=cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(a,"durationInMillis"));cJSON_AddNumberToObject(t,"duration",isfinite(duration)&&duration>=0&&duration<=86400000?duration:0);
  cJSON_AddBoolToObject(t,"playable",false);cJSON_AddStringToObject(t,"playbackStatus","unsupported_authorized_runtime");
  cJSON*preview=cJSON_GetArrayItem(cJSON_GetObjectItemCaseSensitive(a,"previews"),0);cJSON_AddBoolToObject(t,"previewAvailable",!strncmp(apple_text(preview,"url"),"https://",8));
  /* No preview URL is promoted to a full-song stream or download URL. */
  cJSON_AddItemToArray(items,t);
 }
 cJSON_Delete(root);return r;
}
