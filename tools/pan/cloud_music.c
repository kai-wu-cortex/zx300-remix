/* SPDX-License-Identifier: MIT
 * Off-UI-thread NetEase worker and separate Apple Music catalog entry point.
 * Private persistent account sessions; no entitlement override or volume changes.
 */
#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L
#if defined(APPLE_HOST_TEST) && !defined(CLOUD_HOST_TEST)
#define CLOUD_HOST_TEST
#endif
#include <curl/curl.h>
#include "cJSON.h"
#include <mbedtls/md5.h>
#include <mbedtls/version.h>
#include "network_time.h"
/* 2.x keeps fallible MD5 operations under _ret; 3.x uses the short names.
 * The player runtime uses 3.x, while Ubuntu 24.04 test builds use 2.28. */
#if MBEDTLS_VERSION_MAJOR < 3
#define mbedtls_md5 mbedtls_md5_ret
#define mbedtls_md5_starts mbedtls_md5_starts_ret
#define mbedtls_md5_update mbedtls_md5_update_ret
#define mbedtls_md5_finish mbedtls_md5_finish_ret
#endif
#include <mbedtls/aes.h>
#include "../native-cloud/quality.h"
#include "../native-cloud/lrc_format.h"
#include <mbedtls/platform.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/file.h>
#ifndef CLOUD_HOST_TEST
#include <sys/prctl.h>
#include "pan_download_socket.h"
#endif
#include <sys/statvfs.h>
#include <time.h>
#include <unistd.h>
#include <signal.h>
#include <stdbool.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <sys/time.h>
#include <net/if.h>
#include <arpa/inet.h>
#include <poll.h>

#ifndef ROOT
#define ROOT "/tmp/zx300-pan-r22"
#endif
#ifndef CACHE
#define CACHE "/contents/.astrapod-zx300/cloud"
#endif
#ifndef ACCOUNT
#define ACCOUNT "/data/rockbox-zx300/cloud-account"
#endif
#define META_MAX (512u * 1024u)
#define AUDIO_MAX CLOUD_AUDIO_MAX
static volatile sig_atomic_t cancelled;
static void stop_request(int sig){(void)sig;cancelled=1;}
static int transfer(void *p,curl_off_t dt,curl_off_t dn,curl_off_t ut,curl_off_t un)
{(void)p;(void)dt;(void)dn;(void)ut;(void)un;return cancelled?1:0;}
static int ui_mode, stream_mode;
static const char *request_post;
static bool last_download_retryable;
static char stream_path[256], stream_state[272];
static size_t stream_total, stream_ready_at;
static int stream_announced,stream_flac;
/* Publish only after fflush: the decoder must never read sparse/unwritten bytes. */
static int publish_stream(size_t available, int status) {
    if(!stream_ready_at && available>=10) {
        unsigned char header[10];FILE *in=fopen(stream_path,"rb");
        if(!in)return 0;
        size_t got=fread(header,1,sizeof(header),in);fclose(in);
        if(got!=sizeof(header))return 0;
        size_t tag=0;
        if(!memcmp(header,"ID3",3)) {
            if((header[6]|header[7]|header[8]|header[9])&128)return 0;
            tag=10+((size_t)header[6]<<21)+((size_t)header[7]<<14)+((size_t)header[8]<<7)+header[9];
            if(tag>=stream_total)return 0;
        }
        stream_ready_at=tag+65536;
    }
    char tmp[280]; snprintf(tmp,sizeof(tmp),"%s.next",stream_state);
    FILE *f=fopen(tmp,"w"); if(!f)return 0;
    int ok=fprintf(f,"%zu %zu %d\n",available,stream_total,status)>0;
    if(fclose(f))ok=0;
    if(!ok||rename(tmp,stream_state)){unlink(tmp);return 0;}
    if(!stream_announced && status>=0 && ((stream_ready_at && available>=stream_ready_at) || available==stream_total)) {
        const char *name=strrchr(stream_path,'/');
        printf("/CloudMusic/%s\n",name+1);fflush(stdout);stream_announced=1;
    }
    return 1;
}
struct sink { char *data; size_t size, max; FILE *file; mbedtls_md5_context *md5;
    size_t resume_at,published; uint64_t published_ms; long http_status; bool range_ok, retryable; };
/* Coalesce small TLS callbacks into disk-backed chunks. The decoder only sees
 * flushed bytes; no whole-song RAM allocation or parallel CDN connections. */
static int flush_stream(struct sink *s) {
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    uint64_t now=(uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;
    if(s->size!=s->max && s->size-s->published<65536 && now-s->published_ms<250)return 1;
    if(fflush(s->file)||!publish_stream(s->size,0))return 0;
    s->published=s->size;s->published_ms=now;return 1;
}
static const char *err = "request_failed";
/* Validate the response before appending any CDN bytes to a live stream.
 * A server ignoring Range must never concatenate a second MP3 header. */
static size_t audio_header(char *data,size_t n,size_t m,void *ctx) {
    struct sink *s=ctx;if(n&&m>SIZE_MAX/n)return 0;size_t bytes=n*m;
    if(bytes>=256)return bytes;
    char line[256];memcpy(line,data,bytes);line[bytes]=0;
    long status=0;
    if(sscanf(line,"HTTP/%*s %ld",&status)==1){s->http_status=status;s->range_ok=false;}
    else if(!strncasecmp(line,"Content-Range:",14)) {
        unsigned long long start,end,total;char extra;
        s->range_ok=sscanf(line+14," bytes %llu-%llu/%llu %c",&start,&end,&total,&extra)==3 &&
            start==s->resume_at && total==s->max && end==total-1 && start<=end;
    }
    return bytes;
}
static size_t receive(void *data, size_t n, size_t m, void *ctx) {
    struct sink *s = ctx;
    if(cancelled)return 0;
    if(s->file&&s->md5 && (s->resume_at ? s->http_status!=206||!s->range_ok : s->http_status!=200)) {
        err="audio_range_rejected";return 0;
    }
    if (n && m > SIZE_MAX/n) return 0;
    size_t bytes=n*m;
    if (bytes > s->max-s->size) { err="response_too_large"; return 0; }
    if (s->file) {
        if (fwrite(data,1,bytes,s->file)!=bytes) { err="cache_write_failed"; return 0; }
        if (s->md5 && mbedtls_md5_update(s->md5,data,bytes)) return 0;
    } else {
        char *p=realloc(s->data,s->size+bytes+1);
        if (!p) { err="out_of_memory"; return 0; }
        s->data=p; memcpy(p+s->size,data,bytes); p[s->size+bytes]=0;
    }
    s->size+=bytes;
    if(stream_mode && s->file && s->md5 &&
       !flush_stream(s)) {err="stream_publish_failed";return 0;}
    return bytes;
}
static int account_ready(void) {
    struct stat st;
    if(mkdir(ACCOUNT,0700)&&errno!=EEXIST)return 0;
    if(lstat(ACCOUNT,&st)||!S_ISDIR(st.st_mode)||st.st_uid!=geteuid()||(st.st_mode&077))return 0;
    return 1;
}
static int fetch(const char *url, struct sink *s, long seconds) {
    CURL *c=curl_easy_init(); if (!c) return 0;
    s->retryable=false;s->resume_at=s->file&&s->md5?s->size:0;s->http_status=0;s->range_ok=false;
    curl_easy_setopt(c,CURLOPT_URL,url);
#ifndef CLOUD_HOST_TEST
    pan_download_socket(c,stream_flac && s->file && s->md5);
#endif
    /* Session cookies go only to the first-party API, never to artwork/audio
     * CDNs. Credentials remain in private internal storage, not USB storage. */
    int auth=!strncmp(url,"https://music.163.com/api/",26)||!strncmp(url,"https://music.163.com/eapi/",27);
    int account_lock=-1;
    if(auth) {
        if(!account_ready()){curl_easy_cleanup(c);err="account_storage_failed";if(account_lock>=0)close(account_lock);return 0;}
        account_lock=open(ACCOUNT "/transfer.lock",O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC,0600);
        if(account_lock<0||flock(account_lock,LOCK_EX)){if(account_lock>=0)close(account_lock);curl_easy_cleanup(c);return 0;}
        int fd=open(ACCOUNT "/cookies.next",O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600);
        if(fd<0){close(account_lock);curl_easy_cleanup(c);return 0;}close(fd);
        curl_easy_setopt(c,CURLOPT_COOKIEFILE,ACCOUNT "/cookies.txt");
        curl_easy_setopt(c,CURLOPT_COOKIEJAR,ACCOUNT "/cookies.next");
        /* Only the quality payload needs desktop parameters. Daily uses an empty POST. */
        if(request_post&&*request_post)curl_easy_setopt(c,CURLOPT_COOKIE,"os=pc; appver=; osver=; deviceId=pyncm!");
    }
    if(request_post)curl_easy_setopt(c,CURLOPT_POSTFIELDS,request_post);
    curl_easy_setopt(c,CURLOPT_PROXY,"");
    curl_easy_setopt(c,CURLOPT_PROTOCOLS_STR,"https");
    curl_easy_setopt(c,CURLOPT_REDIR_PROTOCOLS_STR,"https");
    curl_easy_setopt(c,CURLOPT_FOLLOWLOCATION,0L);
    curl_easy_setopt(c,CURLOPT_SSL_VERIFYPEER,1L);
    curl_easy_setopt(c,CURLOPT_SSL_VERIFYHOST,2L);
    curl_easy_setopt(c,CURLOPT_CAINFO,ROOT "/ca.pem");
    curl_easy_setopt(c,CURLOPT_IPRESOLVE,CURL_IPRESOLVE_V4);
    curl_easy_setopt(c,CURLOPT_CONNECTTIMEOUT,15L);
    curl_easy_setopt(c,CURLOPT_TIMEOUT,seconds);
    curl_easy_setopt(c,CURLOPT_LOW_SPEED_LIMIT,512L);
    curl_easy_setopt(c,CURLOPT_LOW_SPEED_TIME,20L);
    curl_easy_setopt(c,CURLOPT_MAXFILESIZE_LARGE,(curl_off_t)s->max);
    curl_easy_setopt(c,CURLOPT_NOSIGNAL,1L);
    curl_easy_setopt(c,CURLOPT_NOPROGRESS,0L);
    curl_easy_setopt(c,CURLOPT_XFERINFOFUNCTION,transfer);
    curl_easy_setopt(c,CURLOPT_USERAGENT,request_post?"Mozilla/5.0 NeteaseMusicDesktop/2.10.2.200154":"ZX300-PAN/0.1");
    curl_easy_setopt(c,CURLOPT_REFERER,"https://music.163.com/");
    curl_easy_setopt(c,CURLOPT_WRITEFUNCTION,receive);
    curl_easy_setopt(c,CURLOPT_WRITEDATA,s);
    if(s->file&&s->md5) {
        curl_easy_setopt(c,CURLOPT_HEADERFUNCTION,audio_header);
        curl_easy_setopt(c,CURLOPT_HEADERDATA,s);
        if(s->resume_at)curl_easy_setopt(c,CURLOPT_RESUME_FROM_LARGE,(curl_off_t)s->resume_at);
    }
    CURLcode r=curl_easy_perform(c);
    long status=0; curl_easy_getinfo(c,CURLINFO_RESPONSE_CODE,&status);
    bool status_ok=status==(s->resume_at?206:200);
    s->retryable=!cancelled && (r==CURLE_OPERATION_TIMEDOUT||r==CURLE_COULDNT_CONNECT||
        r==CURLE_COULDNT_RESOLVE_HOST||r==CURLE_INTERFACE_FAILED||r==CURLE_GOT_NOTHING||r==CURLE_SSL_CONNECT_ERROR||
        r==CURLE_RECV_ERROR||r==CURLE_SEND_ERROR||r==CURLE_PARTIAL_FILE||
        ((r==CURLE_OK||r==CURLE_WRITE_ERROR)&&(status==429||status==502||status==503||status==504)));
    last_download_retryable=s->retryable || (s->file&&s->md5&&(status==401||status==403));
    if (r!=CURLE_OK) fprintf(stderr,"transport=%d %s\n",r,curl_easy_strerror(r));
    else if (!status_ok) { err="http_status"; fprintf(stderr,"http_status=%ld\n",status); }
    curl_easy_cleanup(c);
    if(auth) {
        if(r==CURLE_OK&&status==200) {
            int fd=open(ACCOUNT "/cookies.next",O_RDONLY|O_NOFOLLOW);
            if(fd>=0){fsync(fd);close(fd);}
            if(rename(ACCOUNT "/cookies.next",ACCOUNT "/cookies.txt")){err="account_storage_failed";if(account_lock>=0)close(account_lock);return 0;}
            fd=open(ACCOUNT,O_RDONLY|O_DIRECTORY);
            if(fd<0){err="account_storage_failed";if(account_lock>=0)close(account_lock);return 0;}
            int synced=fsync(fd);close(fd);
            if(synced){err="account_storage_failed";if(account_lock>=0)close(account_lock);return 0;}
        } else unlink(ACCOUNT "/cookies.next");
    }
    if(account_lock>=0)close(account_lock);
    return r==CURLE_OK && status_ok;
}
static int fetch_audio(const char *url,struct sink *s) {
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);time_t deadline=t.tv_sec+(stream_flac?1800:240);
    unsigned attempts=stream_flac?32:5;
    for(unsigned attempt=0;attempt<attempts&&!cancelled;attempt++) {
        clock_gettime(CLOCK_MONOTONIC,&t);long left=deadline-t.tv_sec;if(left<=0)break;
        /* Healthy downloads may exceed a minute. Only stalled transfers should
         * reconnect; retain the bounded overall deadline and low-speed guard. */
        if(fetch(url,s,left))return 1;
        if(!s->retryable||s->size>=s->max||attempt+1==attempts)return 0;
        fprintf(stderr,"audio_download_retry attempt=%u received=%zu total=%zu\n",attempt+1,s->size,s->max);
        /* Keep the published prefix playable during reconnect; same inode and
         * MD5 context, no rewind, duplicate bytes or unbounded retry loop. */
        for(unsigned i=0;i<(10u<<(attempt<4?attempt:4))&&!cancelled;i++)usleep(100000);
    }
    err=cancelled?"request_cancelled":"audio_download_timeout";return 0;
}
static cJSON *json_get_timeout(const char *url,long timeout) {
    struct sink s={.max=META_MAX};
    int ok=fetch(url,&s,timeout);
    cJSON *j=ok && s.data ? cJSON_ParseWithLength(s.data,s.size+1):NULL;
    free(s.data);
    const cJSON *code=cJSON_GetObjectItemCaseSensitive(j,"code");
    if (!cJSON_IsNumber(code) || code->valueint!=200) {
        if (ok) err="service_response_rejected";
        cJSON_Delete(j); return NULL;
    }
    return j;
}
static cJSON *json_get(const char *url){return json_get_timeout(url,35);}
static int numeric_id(const char *s) {
    size_t n=strlen(s); if (!n || n>16) return 0;
    for (size_t i=0;i<n;i++) if (s[i]<'0'||s[i]>'9') return 0;
    return strspn(s,"0")!=n;
}
static const char *str(const cJSON *j,const char *key) {
    const cJSON *v=cJSON_GetObjectItemCaseSensitive(j,key);
    return cJSON_IsString(v)?v->valuestring:NULL;
}
static int emit(cJSON *j) {
    char *text=cJSON_PrintUnformatted(j); if (!text) return 0;
    puts(text); free(text); return 1;
}
static int save_text(const char *id,const char *ext,const char *text) {
    char path[256],tmp[256];snprintf(path,sizeof(path),CACHE "/%s.%s",id,ext);
    snprintf(tmp,sizeof(tmp),CACHE "/%s.%s.new",id,ext);
    int fd=open(tmp,O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW|O_NONBLOCK,0600);
    if(fd<0)return 0;
    FILE *f=fdopen(fd,"wb");if(!f){close(fd);return 0;}
    int ok=fwrite(text,1,strlen(text),f)==strlen(text);
    if(fflush(f)||fsync(fileno(f)))ok=0;
    if(fclose(f))ok=0;
    if(ok&&!rename(tmp,path))return 1;
    unlink(tmp);return 0;
}
static int cached_valid(const char *id) {
    char path[256],expected[40]={0};snprintf(path,sizeof(path),CACHE "/%s.md5",id);
    FILE *f=fopen(path,"rb");if(!f)return 0;size_t n=fread(expected,1,32,f);fclose(f);if(n!=32)return 0;
    snprintf(path,sizeof(path),CACHE "/%s.mp3",id);f=fopen(path,"rb");if(!f)return 0;
    mbedtls_md5_context md;mbedtls_md5_init(&md);mbedtls_md5_starts(&md);
    unsigned char buf[8192],digest[16];char hex[33];size_t total=0;
    while((n=fread(buf,1,sizeof(buf),f))){total+=n;if(total>AUDIO_MAX||cancelled)break;mbedtls_md5_update(&md,buf,n);}
    int ok=!ferror(f)&&total>0&&total<=AUDIO_MAX&&!cancelled;fclose(f);mbedtls_md5_finish(&md,digest);mbedtls_md5_free(&md);
    for(int i=0;i<16;i++)snprintf(hex+i*2,3,"%02x",digest[i]);
    if(ok&&!strcmp(expected,hex)){printf("/CloudMusic/%s.mp3\n",id);return 1;}return 0;
}
static void field(const char *s) {
    if(!s)s="";
    size_t len=strlen(s);if(len>240){len=240;while(len&&((unsigned char)s[len]&0xc0)==0x80)len--;}
    for(size_t i=0;i<len;i++)putchar((unsigned char)s[i]<32?' ':s[i]);
}
static int song_rows(cJSON *songs) {
    int count=cJSON_GetArraySize(songs);if(count>20)count=20;
    for(int i=0;i<count;i++) {
        cJSON *s=cJSON_GetArrayItem(songs,i),*id=cJSON_GetObjectItemCaseSensitive(s,"id");
        if(!cJSON_IsNumber(id)||id->valuedouble<=0)continue;
        char sid[32];snprintf(sid,sizeof(sid),"%.0f",id->valuedouble);if(!numeric_id(sid))continue;
        char *meta=cJSON_PrintUnformatted(s);if(meta){save_text(sid,"json",meta);free(meta);}
        cJSON *d=cJSON_GetObjectItemCaseSensitive(s,"duration");
        if(!d)d=cJSON_GetObjectItemCaseSensitive(s,"dt");
        printf("%s\t%d\t",sid,cJSON_IsNumber(d)?d->valueint:0);field(str(s,"name"));putchar('\t');
        cJSON *artists=cJSON_GetObjectItemCaseSensitive(s,"artists");if(!artists)artists=cJSON_GetObjectItemCaseSensitive(s,"ar");
        field(str(cJSON_GetArrayItem(artists,0),"name"));putchar('\n');
    }return 1;
}
static int search_rows(cJSON *j) {
    return song_rows(cJSON_GetObjectItemCaseSensitive(cJSON_GetObjectItemCaseSensitive(j,"result"),"songs"));
}
#include "cloud_account.inc"
#include "../native-cloud/artwork_file.h"
static const char *cover_url(cJSON *song) {
    const char *s=str(cJSON_GetObjectItemCaseSensitive(song,"al"),"picUrl");
    return s&&*s?s:str(cJSON_GetObjectItemCaseSensitive(song,"album"),"picUrl");
}
static int artwork(const char *id) {
    if(!artwork_key_valid(id))return 0;
    bool album=id[0]=='a',thumb=album||id[0]=='s';
    const char *key=thumb?id+1:id;
    char path[256],buf[16384];snprintf(path,sizeof(path),CACHE "/%s.jpg",id);
    int fd=artwork_open(path,NULL,NULL);
    if(fd>=0){close(fd);puts(path);return 1;}
    snprintf(path,sizeof(path),album?ALBUM_META "/%s.cover":CACHE "/%s.json",key);
    fd=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    FILE *f=fd>=0?fdopen(fd,"rb"):NULL;size_t n=0;
    if(!f&&fd>=0)close(fd);
    if(f){n=fread(buf,1,sizeof(buf)-1,f);fclose(f);}buf[n]=0;
    cJSON *j=album?NULL:cJSON_Parse(buf),*detail=NULL;
    const char *src=album?(n<=1024?buf:NULL):cover_url(j);
    if(!src||!*src){
        char api[256];
        if(album){
            snprintf(api,sizeof(api),"https://music.163.com/api/v1/album/%s",key);
            detail=json_get_timeout(api,10);
            src=str(cJSON_GetObjectItemCaseSensitive(detail,"album"),"picUrl");
        }else{
            snprintf(api,sizeof(api),"https://music.163.com/api/song/detail/?id=%s&ids=%%5B%s%%5D",key,key);
            detail=json_get(api);
            src=cover_url(cJSON_GetArrayItem(cJSON_GetObjectItemCaseSensitive(detail,"songs"),0));
        }
    }
    CURLU *u=curl_url();char *host=NULL,*url=NULL;int ok=0;
    if(!src||!*src||!u||curl_url_set(u,CURLUPART_URL,src,CURLU_DISALLOW_USER)||curl_url_get(u,CURLUPART_HOST,&host,0))goto done;
    size_t hn=strlen(host);if(hn<=14||strcmp(host+hn-14,".music.126.net"))goto done;
    if(curl_url_set(u,CURLUPART_SCHEME,"https",0)||curl_url_set(u,CURLUPART_QUERY,thumb?"param=240y240":"param=480y480",0)||curl_url_get(u,CURLUPART_URL,&url,0))goto done;
    /* Stream the response directly to scratch. Reject partial files before
     * publishing, without growing a second whole-image buffer in the worker. */
    char tmp[256];snprintf(path,sizeof(path),CACHE "/%s.jpg",id);snprintf(tmp,sizeof(tmp),CACHE "/%s.jpg.new",id);
    int out=open(tmp,O_RDWR|O_CREAT|O_TRUNC|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC,0600);
    if(out<0)goto done;
    f=fdopen(out,"w+b");
    if(!f){close(out);unlink(tmp);goto done;}
    struct sink s={.max=CLOUD_ART_MAX,.file=f};
    size_t stored=0;
    ok=fetch(url,&s,20)&&!fflush(f)&&artwork_info(out,&stored,NULL)&&stored==s.size;
    if(fclose(f))ok=0;
    if(ok&&rename(tmp,path))ok=0;
    if(!ok)unlink(tmp);
done:
    curl_free(host);curl_free(url);curl_url_cleanup(u);cJSON_Delete(detail);cJSON_Delete(j);return ok;
}
#include "cloud_quality.inc"
#include "range_download.h"
static int cache_song(const char *id) {
    if(!stream_mode&&ui_mode&&!strcmp(requested_quality(),"default")&&cached_valid(id))return 1;
    const uint64_t started_ms=stream_mode?range_clock():0;
    cJSON *j=quality_song_url(id); if (!j) return 0;
    cJSON *song=cJSON_GetArrayItem(cJSON_GetObjectItemCaseSensitive(j,"data"),0);
    const cJSON *code=cJSON_GetObjectItemCaseSensitive(song,"code");
    const char *url=str(song,"url"), *type=str(song,"type"), *hash=str(song,"md5");
    const cJSON *size=cJSON_GetObjectItemCaseSensitive(song,"size");
    const cJSON *trial=cJSON_GetObjectItemCaseSensitive(song,"freeTrialInfo");
    if (!cJSON_IsNumber(code)||code->valueint!=200||!url||!type||
        (trial&&!cJSON_IsNull(trial))) { err="song_not_available_without_login_or_full_access"; cJSON_Delete(j); return 0; }
    if(strcmp(type,"mp3")&&strcmp(type,"flac")){err="unsupported_source_format";cJSON_Delete(j);return 0;}
    stream_flac=!strcmp(type,"flac");
    if (!cJSON_IsNumber(size)||size->valuedouble<1||size->valuedouble>AUDIO_MAX) {
        err="audio_exceeds_cache_limit"; cJSON_Delete(j); return 0;
    }
    /* Service often returns an HTTP CDN URL; require the SAME resource over TLS. */
    CURLU *u=curl_url(); char *host=NULL,*scheme=NULL,*secure=NULL,*user=NULL;
    int ok=0; FILE *f=NULL; char part[256]={0},path[256];char *write_buffer=NULL;
    mbedtls_md5_context md5; mbedtls_md5_init(&md5);
    if (!u || curl_url_set(u,CURLUPART_URL,url,0) || curl_url_get(u,CURLUPART_HOST,&host,0) ||
        curl_url_get(u,CURLUPART_SCHEME,&scheme,0)) { err="invalid_audio_url"; goto done; }
    const char suffix[]=".music.126.net";
    size_t hn=strlen(host),sn=strlen(suffix);
    if (hn<=sn||strcmp(host+hn-sn,suffix)||(strcmp(scheme,"http")&&strcmp(scheme,"https"))||
        !curl_url_get(u,CURLUPART_USER,&user,0)) { err="unexpected_audio_host"; goto done; }
    if (curl_url_set(u,CURLUPART_SCHEME,"https",0)||curl_url_get(u,CURLUPART_URL,&secure,0)) goto done;
    if (mkdir(CACHE,0700)<0 && errno!=EEXIST) { err="cache_directory_failed"; goto done; }
    struct statvfs space;
    if (statvfs(CACHE,&space) || (double)space.f_bavail*space.f_frsize < size->valuedouble+4u*1024u*1024u) {
        err="insufficient_cache_space"; goto done;
    }
    snprintf(path,sizeof(path),CACHE "/%s.mp3",id);
    snprintf(part,sizeof(part),CACHE "/%s.XXXXXX",id);
    if(stream_mode) {
        snprintf(part,sizeof(part),CACHE "/stream-%s-%ld.mp3",id,(long)getpid());
        snprintf(stream_path,sizeof(stream_path),"%s",part);
        snprintf(stream_state,sizeof(stream_state),"%s.state",part);
        stream_total=(size_t)size->valuedouble;
    }
    int fd=stream_mode?open(part,O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW,0600):mkstemp(part);
    if (fd<0) { err="cache_open_failed"; goto done; }
    /* Native FLAC reads length from verified state. Grow it with received data
     * instead of zero-filling a large FAT file before the first network byte.
     * Legacy MP3 readers still require the reserved logical file size. */
    if(stream_mode && (!quality_metadata(part,song)||(!stream_flac&&ftruncate(fd,stream_total))||!publish_stream(0,0))) {close(fd);goto done;}
    f=fdopen(fd,"w+b"); if (!f) { close(fd); goto done; }
    /* Batch small radio/TLS fragments into one flushed block. The buffer
     * is optional and remains owned by this worker until fclose. */
    if(stream_mode){
        write_buffer=malloc(STREAM_BLOCK);
        if(write_buffer&&setvbuf(f,write_buffer,_IOFBF,STREAM_BLOCK)){
            free(write_buffer);write_buffer=NULL;
        }
    }
    mbedtls_md5_starts(&md5);
    struct sink body={.max=(size_t)size->valuedouble,.file=f,.md5=&md5};
    if(stream_mode){
        if(!fetch_ranges(secure,f,body.max))goto done;
        /* Out-of-order network arrival is not hash order. Verify the complete
         * disk file with a bounded buffer before publishing status=1. */
        if(fflush(f)||fseek(f,0,SEEK_SET))goto done;
        unsigned char block[65536];size_t got;
        while((got=fread(block,1,sizeof(block),f))>0){if(cancelled||mbedtls_md5_update(&md5,block,got))goto done;body.size+=got;}
        if(ferror(f))goto done;
    }else if (!fetch_audio(secure,&body)) goto done;
    if (body.size!=(size_t)size->valuedouble) { err="incomplete_audio"; goto done; }
    unsigned char digest[16]; char hex[33];
    mbedtls_md5_finish(&md5,digest);
    for (int i=0;i<16;i++) snprintf(hex+i*2,3,"%02x",digest[i]);
    if (!hash || strlen(hash)!=32 || strcmp(hash,hex)) { err="audio_checksum_mismatch"; goto done; }
    if (fflush(f)||fsync(fileno(f))) { err="cache_flush_failed"; goto done; }
    if (fclose(f)) { f=NULL; goto done; } f=NULL;
    if(stream_mode) {
        if(!publish_stream(stream_total,1))goto done;
        fprintf(stderr,"stream_complete bytes=%zu\n",stream_total);
        uint64_t elapsed_ms=range_clock()-started_ms;
        if(elapsed_ms)fprintf(stderr,"stream_verified elapsed_ms=%llu bytes_per_sec=%llu\n",
                (unsigned long long)elapsed_ms,(unsigned long long)stream_total*1000/elapsed_ms);
        part[0]=0;ok=1;goto done;
    }
    if (rename(part,path)) { err="cache_commit_failed"; goto done; } part[0]=0;
    if(!save_text(id,"md5",hex)){err="cache_metadata_failed";goto done;}
    if(ui_mode){printf("/CloudMusic/%s.mp3\n",id);ok=1;goto done;}
    cJSON *result=cJSON_CreateObject();
    cJSON_AddBoolToObject(result,"ok",1); cJSON_AddStringToObject(result,"path",path);
    cJSON_AddStringToObject(result,"song_id",id); cJSON_AddNumberToObject(result,"bytes",body.size);
    cJSON_AddStringToObject(result,"md5",hex); ok=emit(result); cJSON_Delete(result);
done:
    if(f)fclose(f);
    free(write_buffer);
    if(stream_mode && !ok && *stream_state)publish_stream(0,-1);
    /* Streaming readers retain this inode until the UI stops playback. */
    if(part[0] && !stream_mode)unlink(part);
    mbedtls_md5_free(&md5); curl_free(host);curl_free(scheme);curl_free(secure);curl_free(user);
    curl_url_cleanup(u); cJSON_Delete(j); return ok;
}
#include "../apple-music/worker.h"
int main(int argc,char **argv) {
    /* Do not touch NetEase account, cache or playback state for this command. */
    if(argc>=2&&!strcmp(argv[1],"apple-catalog"))return am_catalog_main(argc,argv);
    if(argc>=2&&!strcmp(argv[1],"apple-art"))return am_art_main(argc,argv);
    if(argc==3&&!strncmp(argv[1],"ui-",3)){ui_mode=1;argv[1]+=3;}
    stream_mode=argc==3&&!strcmp(argv[1],"stream");
#ifndef CLOUD_HOST_TEST
    if(stream_mode) {
        pid_t parent=getppid();
        if(parent==1||prctl(PR_SET_PDEATHSIG,SIGTERM)||getppid()!=parent)return 1;
    }
#endif
    int account_cmd=argc==3&&(!strcmp(argv[1],"login")||!strcmp(argv[1],"login-poll")||!strcmp(argv[1],"account")||!strcmp(argv[1],"logout")||!strcmp(argv[1],"favorites")||!strcmp(argv[1],"daily")||!strcmp(argv[1],"playlists")||!strcmp(argv[1],"playlist")||!strcmp(argv[1],"albums")||!strcmp(argv[1],"album")||!strcmp(argv[1],"like")||!strcmp(argv[1],"unlike")||!strcmp(argv[1],"liked")||!strcmp(argv[1],"verify"));
    if(argc!=3 || (!stream_mode&&!account_cmd&&strcmp(argv[1],"search")&&strcmp(argv[1],"lyrics")&&strcmp(argv[1],"cache")&&strcmp(argv[1],"probe")&&strcmp(argv[1],"source-info")&&strcmp(argv[1],"art"))) {
        fprintf(stderr,"usage: cloud-music search TEXT | daily OFFSET | albums OFFSET | album ID:OFFSET | lyrics SONG_ID | cache SONG_ID | probe HTTPS_URL\n"); return 2;
    }
    umask(077);
    if(!strcmp(argv[1],"logout"))return account_command("logout",argv[2])?0:1;
    signal(SIGTERM,stop_request);signal(SIGINT,stop_request);mkdir(CACHE,0700);
    if(!network_clock_ready(time(NULL))) { fprintf(stderr,"clock_needs_sync\n"); return 3; }
    /* Linux 3.10 lacks getrandom. Use the kernel CSPRNG only after this boot's
     * persistent seed initialization; never substitute timestamps or rand(). */
    if(access(ROOT "/entropy-ready",R_OK)) { fprintf(stderr,"entropy_needs_seed\n"); return 3; }
#ifndef CLOUD_HOST_TEST
    mbedtls_platform_dev_random="/dev/urandom";
#endif
    if(curl_global_init(CURL_GLOBAL_DEFAULT)) return 4;
    int ok=0;
    if(account_cmd)ok=account_command(argv[1],argv[2]);
    else if(!strcmp(argv[1],"probe")) {
        struct sink s={.max=META_MAX};
        ok=fetch(argv[2],&s,35);
        if(ok)printf("{\"ok\":true,\"bytes\":%zu}\n",s.size);
        free(s.data);
    }else if(!strcmp(argv[1],"search")) {
        if(strlen(argv[2])>256||!*argv[2]) { err="invalid_query"; goto done; }
        CURL *c=curl_easy_init();
        char *q=c?curl_easy_escape(c,argv[2],0):NULL;
        if(q) {
            char url[1200];snprintf(url,sizeof(url),"https://music.163.com/api/search/get/web?s=%s&type=1&limit=20&offset=0",q);
            cJSON *j=json_get(url);if(j){ok=ui_mode?search_rows(j):emit(j);cJSON_Delete(j);}curl_free(q);
        }
        curl_easy_cleanup(c);
    }else if(!strcmp(argv[1],"art"))ok=artwork(argv[2]);
    else if(!numeric_id(argv[2])) err="invalid_song_id";
    else if(!strcmp(argv[1],"source-info"))ok=quality_probe(argv[2]);
    else if(stream_mode||!strcmp(argv[1],"cache")) ok=cache_song(argv[2]);
    else {
        char url[256];snprintf(url,sizeof(url),"https://music.163.com/api/song/lyric?id=%s&lv=-1&kv=-1&tv=-1",argv[2]);
        cJSON *j=json_get(url);if(j){
            if(ui_mode){const char *lrc=str(cJSON_GetObjectItemCaseSensitive(j,"lrc"),"lyric");
                if(lrc&&strlen(lrc)<=ZX_LRC_MAX&&lrc[strspn(lrc," \r\n\t")]){
                    const char *translation=str(cJSON_GetObjectItemCaseSensitive(j,"tlyric"),"lyric");
                    char *merged=zx_lrc_bilingual(lrc,translation);
                    const char *text=merged?merged:lrc;
                    ok=save_text(argv[2],"lrc",text);
                    if(ok)puts(text);
                    free(merged);
                }else {err="no_lyrics";ok=0;}}
            else ok=emit(j);
            cJSON_Delete(j);
        }
    }
done:
    if(!ok){fprintf(stderr,"error=%s\n",err);if(stream_mode)fprintf(stderr,"download_retryable=%d\n",!cancelled&&last_download_retryable?1:0);}
    curl_global_cleanup();return ok?0:1;
}
