/* SPDX-License-Identifier: MIT
 * EAPI request adapted from Suxiaoqinx/Netease_url music_api.py (MIT),
 * commit 9a2df50ca2a6fade8e248ed0a62efbc1dd0f5fe5. See THIRD_PARTY notices.
 * First-party HTTPS only; credentials never go to a resolver service.
 */
static const char *requested_quality(void){return cloud_quality_or_default(getenv("ZX300_CLOUD_QUALITY"));}
static cJSON *quality_payload(const char *id,const char *level){
 if(!numeric_id(id)||!cloud_quality_valid(level)||!strcmp(level,"default"))return NULL;
 cJSON *p=cJSON_CreateObject(),*ids=cJSON_CreateArray();
 if(!p||!ids){cJSON_Delete(p);cJSON_Delete(ids);return NULL;}
 cJSON_AddItemToArray(ids,cJSON_CreateNumber(strtod(id,NULL)));cJSON_AddItemToObject(p,"ids",ids);
 cJSON_AddStringToObject(p,"level",level);cJSON_AddStringToObject(p,"encodeType","flac");
 cJSON_AddStringToObject(p,"header","{\"os\":\"pc\",\"appver\":\"\",\"osver\":\"\",\"deviceId\":\"pyncm!\"}");
 if(!strcmp(level,"sky"))cJSON_AddStringToObject(p,"immerseType","c51");return p;
}
static char *quality_params(const char *payload){
 const char *path="/api/song/enhance/player/url/v1";
 char digest_input[4096],plain[4096],hex[33];unsigned char digest[16];
 int n=snprintf(digest_input,sizeof(digest_input),"nobody%suse%smd5forencrypt",path,payload);
 if(n<0||n>=(int)sizeof(digest_input)||mbedtls_md5((unsigned char*)digest_input,n,digest))return NULL;
 for(int i=0;i<16;i++)snprintf(hex+2*i,3,"%02x",digest[i]);
 n=snprintf(plain,sizeof(plain),"%s-36cd479b6b5-%s-36cd479b6b5-%s",path,payload,hex);
 if(n<0||n>(int)sizeof(plain)-16)return NULL;
 int padded=(n/16+1)*16;memset(plain+n,padded-n,padded-n);
 char *params=malloc(8+(size_t)padded*2);if(!params)return NULL;memcpy(params,"params=",7);
 mbedtls_aes_context aes;mbedtls_aes_init(&aes);int ok=!mbedtls_aes_setkey_enc(&aes,(const unsigned char*)"e82ckenh8dichen8",128);
 for(int i=0;i<padded&&ok;i+=16){unsigned char block[16];ok=!mbedtls_aes_crypt_ecb(&aes,MBEDTLS_AES_ENCRYPT,(unsigned char*)plain+i,block);for(int k=0;k<16;k++)snprintf(params+7+(i+k)*2,3,"%02x",block[k]);}
 mbedtls_aes_free(&aes);if(!ok){free(params);return NULL;}return params;
}
static cJSON *quality_song_url(const char *id){
 const char *level=requested_quality();
 if(!strcmp(level,"default")){char api[256];snprintf(api,sizeof(api),"https://music.163.com/api/song/enhance/player/url?ids=%%5B%s%%5D&br=128000",id);return json_get(api);}
 cJSON *p=quality_payload(id,level);char *payload=p?cJSON_PrintUnformatted(p):NULL;char *params=payload?quality_params(payload):NULL;
 cJSON_Delete(p);free(payload);if(!params){err="quality_request_failed";return NULL;}
 struct sink s={.max=META_MAX};request_post=params;
 int ok=fetch("https://music.163.com/eapi/song/enhance/player/url/v1",&s,35);request_post=NULL;free(params);
 cJSON *j=ok&&s.data?cJSON_ParseWithLength(s.data,s.size+1):NULL;free(s.data);return j;
}
static int quality_metadata(const char *path,const cJSON *song){
 cJSON *j=cJSON_CreateObject();if(!j)return 0;
 cJSON_AddStringToObject(j,"requested",requested_quality());
 const char *level=str(song,"level"),*type=str(song,"type");
 cJSON_AddStringToObject(j,"level",cloud_quality_valid(level)?level:!strcmp(requested_quality(),"default")?"standard":"unknown");
 cJSON_AddStringToObject(j,"format",type?type:"");
 const char *keys[]={"br","sr","bitDepth"};for(unsigned i=0;i<3;i++){cJSON*v=cJSON_GetObjectItemCaseSensitive(song,keys[i]);if(cJSON_IsNumber(v))cJSON_AddNumberToObject(j,keys[i],v->valuedouble);}
 char *data=cJSON_PrintUnformatted(j);char meta[300];snprintf(meta,sizeof(meta),"%s.quality",path);
 int fd=open(meta,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);int ok=fd>=0&&data&&write(fd,data,strlen(data))==(ssize_t)strlen(data);if(fd>=0){if(fsync(fd))ok=0;if(close(fd))ok=0;}
 free(data);cJSON_Delete(j);return ok;
}
/* Local diagnostics expose capability only, never URLs or account material. */
static int quality_probe(const char *id){
 cJSON*j=quality_song_url(id);if(!j)return 0;
 cJSON*s=cJSON_GetArrayItem(cJSON_GetObjectItemCaseSensitive(j,"data"),0),*trial=cJSON_GetObjectItemCaseSensitive(s,"freeTrialInfo"),*out=cJSON_CreateObject();
 const char *url=str(s,"url"),*format=str(s,"type"),*level=str(s,"level");
 cJSON_AddStringToObject(out,"requested",requested_quality());cJSON_AddStringToObject(out,"level",cloud_quality_valid(level)?level:"unknown");cJSON_AddStringToObject(out,"format",format?format:"");
 cJSON*v=cJSON_GetObjectItemCaseSensitive(s,"code");int code=cJSON_IsNumber(v)?v->valueint:0;cJSON_AddNumberToObject(out,"code",code);
 cJSON_AddBoolToObject(out,"available",code==200&&url&&*url&&(!trial||cJSON_IsNull(trial))&&format&&(!strcmp(format,"mp3")||!strcmp(format,"flac")));
 const char *keys[]={"br","sr","bitDepth","size"};for(unsigned i=0;i<4;i++){v=cJSON_GetObjectItemCaseSensitive(s,keys[i]);if(cJSON_IsNumber(v))cJSON_AddNumberToObject(out,keys[i],v->valuedouble);}
 int ok=emit(out);cJSON_Delete(out);cJSON_Delete(j);return ok;
}
