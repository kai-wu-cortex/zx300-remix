/* SPDX-License-Identifier: MIT. Reuse only completed streams owned by this
 * session. A private descriptor remains valid across a queue change. */
#ifndef ZX300_CACHE_STREAM_H
#define ZX300_CACHE_STREAM_H
#include <sys/stat.h>
struct cache_stream {
    int fd;
    unsigned bytes;
    cJSON *quality;
};
static void cache_stream_close(struct cache_stream *s){
    if(s->quality){close(s->fd);cJSON_Delete(s->quality);}
    *s=(struct cache_stream){0};
}
static bool cache_stream_open(struct cache_stream *s,const char *path,
                              const char *id,const char *quality){
    if(!native_id(id)||!*quality||s->quality)return false;
    char prefix[512];
    int len=snprintf(prefix,sizeof(prefix),NCACHE "/stream-%s-",id);
    if(len<=0||(size_t)len>=sizeof(prefix)||strncmp(path,prefix,(size_t)len))return false;
    const char *pid=path+len;
    size_t digits=strspn(pid,"0123456789");
    if(!digits||digits>10||strcmp(pid+digits,".mp3"))return false;
    unsigned received=0,total=0;
    if(native_stream_progress(path,&received,&total)!=1||!total||received!=total)return false;
    cJSON *q=cache_source_info(path);
    if(!q||strcmp(nstr(q,"requested"),quality)){cJSON_Delete(q);return false;}
    int fd=cache_open(path);
    struct stat st;
    if(fd<0||fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size!=(off_t)total){
        if(fd>=0)close(fd);
        cJSON_Delete(q);return false;
    }
    *s=(struct cache_stream){.fd=fd,.bytes=total,.quality=q};
    return true;
}
static bool cache_stream_borrow(struct cache_stream *s,const char *id,const char *quality){
    const cJSON *current=native_song();
    if(current&&!*nstr(current,"localPath")&&!strcmp(nstr(current,"id"),id)&&
       cache_stream_open(s,native.stream_path,id,quality))return true;
    return !native.prefetch_failed&&!strcmp(native.prefetch_id,id)&&
           cache_stream_open(s,native.prefetch_path,id,quality);
}
#endif
