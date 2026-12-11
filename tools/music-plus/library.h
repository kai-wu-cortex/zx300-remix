/* SPDX-License-Identifier: MIT. Local Music+ library; never uses an account. */
#ifndef MUSIC_PLUS_STORE
#define MUSIC_PLUS_STORE "/data/rockbox-zx300/music-plus.json"
#endif
/* Legacy rows without a source originate from the NetEase worker only. */
static bool plus_playable(const cJSON*song){
 const cJSON*source=cJSON_GetObjectItemCaseSensitive(song,"source");
 return cJSON_IsObject(song)&&(!source||(cJSON_IsString(source)&&!strcmp(source->valuestring,"netease")))&&!cJSON_IsFalse(cJSON_GetObjectItemCaseSensitive(song,"playable"));
}
static cJSON *plus_read(void){
 FILE*f=fopen(MUSIC_PLUS_STORE,"rb");if(!f){if(errno!=ENOENT)return NULL;cJSON*j=cJSON_CreateObject();cJSON_AddBoolToObject(j,"netease",true);cJSON_AddArrayToObject(j,"favorites");return j;}
 char *buf=malloc(262145);if(!buf){fclose(f);return NULL;}size_t n=fread(buf,1,262145,f);bool ok=!ferror(f)&&n<=262144;fclose(f);cJSON*j=ok?cJSON_ParseWithLength(buf,n):NULL;free(buf);
 if(!cJSON_IsObject(j)||!cJSON_IsArray(cJSON_GetObjectItem(j,"favorites"))){cJSON_Delete(j);return NULL;}return j;
}
static bool plus_write(cJSON*j){char *s=cJSON_PrintUnformatted(j);if(!s)return false;bool ok=strlen(s)<=262144&&cache_write(MUSIC_PLUS_STORE ".next",s)&&!rename(MUSIC_PLUS_STORE ".next",MUSIC_PLUS_STORE);free(s);return ok;}
static bool plus_enabled(void){cJSON*j=plus_read();bool ok=cJSON_IsTrue(cJSON_GetObjectItem(j,"netease"));cJSON_Delete(j);return ok;}
static int plus_find(cJSON*a,const char*id){for(int i=0;i<cJSON_GetArraySize(a);i++){cJSON*s=cJSON_GetArrayItem(a,i);if(!strcmp(nstr(s,"source"),"netease")&&!strcmp(nstr(s,"id"),id))return i;}return -1;}
static bool plus_liked(const char*id){cJSON*j=plus_read();bool yes=plus_find(cJSON_GetObjectItem(j,"favorites"),id)>=0;cJSON_Delete(j);return yes;}
static bool plus_favorite(cJSON*song,bool add){
 if(!cJSON_IsObject(song)||!native_id(nstr(song,"id"))||strlen(nstr(song,"name"))>512||strlen(nstr(song,"artist"))>512)return false;
 if(*nstr(song,"source")&&strcmp(nstr(song,"source"),"netease"))return false;
 cJSON*j=plus_read();if(!j)return false;cJSON*a=cJSON_GetObjectItem(j,"favorites");int at=plus_find(a,nstr(song,"id"));
 if(!add&&at>=0)cJSON_DeleteItemFromArray(a,at);
 if(add&&at<0){if(cJSON_GetArraySize(a)>=200){cJSON_Delete(j);return false;}cJSON*s=cJSON_CreateObject();cJSON_AddStringToObject(s,"source","netease");cJSON_AddStringToObject(s,"id",nstr(song,"id"));cJSON_AddStringToObject(s,"name",nstr(song,"name"));cJSON_AddStringToObject(s,"artist",nstr(song,"artist"));cJSON_AddNumberToObject(s,"duration",nint(song,"duration"));cJSON_AddItemToArray(a,s);}
 bool ok=plus_write(j);cJSON_Delete(j);return ok;
}
