/* SPDX-License-Identifier: MIT. Read-only RX2 lookup for Sony library matching.
 * Included after cache.h. Never creates a cache directory, lock or database. */
#ifndef ZX_SONY_CACHED_H
#define ZX_SONY_CACHED_H

extern uint32_t zx_sony_cached_rate(const unsigned char *,size_t,const unsigned char *,size_t,
                                    const unsigned char *,size_t,uint32_t,int32_t,
                                    int32_t (*)(int32_t,uint32_t,unsigned char *,size_t));

static int32_t sony_cached_read(int32_t fd,uint32_t at,unsigned char *dst,size_t count){
    return pread(fd,dst,count,(off_t)at)==(ssize_t)count;
}

static bool sony_cached_same(const char *path,const struct stat *before){
    struct stat after;
    return !lstat(path,&after)&&S_ISREG(after.st_mode)&&
           after.st_dev==before->st_dev&&after.st_ino==before->st_ino&&
           after.st_size==before->st_size&&after.st_mtime==before->st_mtime&&
           after.st_ctime==before->st_ctime
#ifdef __linux__
           &&after.st_mtim.tv_nsec==before->st_mtim.tv_nsec
           &&after.st_ctim.tv_nsec==before->st_ctim.tv_nsec
#endif
           ;
}

/* Last successful lookup, private to the single launcher event loop. A GET
 * alone never enables monitoring: the close action must carry the same ID. */
struct sony_candidate {
    char id[19],path[540];
    struct stat file,record,meta;
};
static struct sony_candidate sony_target;

static bool sony_target_current(const char *id){
    if(!*sony_target.id||!id||strcmp(id,sony_target.id))return false;
    char state[512],metadata[512];
    snprintf(state,sizeof(state),OFFLINE "/%s.mp3.state",sony_target.id);
    snprintf(metadata,sizeof(metadata),OFFLINE "/%s.json",sony_target.id);
    return sony_cached_same(metadata,&sony_target.meta)&&
           sony_cached_same(state,&sony_target.record)&&
           sony_cached_same(sony_target.path,&sony_target.file);
}

/* Reacquire the publication lock on confirmation: the original lookup
 * could have happened before a batch writer started replacing the file. */
static bool sony_confirm_target(const char *id){
    const char *guard=OFFLINE "/.write.lock";
    int lock=open(guard,O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
    if(lock<0)return false;
    struct stat policy;
    bool ok=!fstat(lock,&policy)&&S_ISREG(policy.st_mode)&&!flock(lock,LOCK_SH|LOCK_NB)&&
            sony_target_current(id)&&sony_cached_same(guard,&policy);
    close(lock);
    return ok;
}

/* The UI must not wait behind a batch publish or delete. The cache writer
 * creates this lock before publishing RX2 and holds LOCK_EX through rename. */
static char *sony_cached_track(const char *id){
    memset(&sony_target,0,sizeof(sony_target));
    if(!id||strlen(id)>=sizeof(sony_target.id)||!cache_id(id)||!library_directory(NCACHE,false)||
       !library_directory(OFFLINE,false)||!library_dirs(false))return NULL;
    const int flags=O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW;
    const char *guard=OFFLINE "/.write.lock";
    int lock=open(guard,flags),side=-1,audio=-1;
    if(lock<0)return NULL;
    char key[512],path[540],record[540],metadata[512];
    unsigned char state[320];
    struct stat policy,st,track,meta;
    cJSON *song=NULL,*out=NULL;
    char *result=NULL;
    if(fstat(lock,&policy)||!S_ISREG(policy.st_mode)||flock(lock,LOCK_SH|LOCK_NB))goto done;
    snprintf(key,sizeof(key),OFFLINE "/%s.mp3",id);
    snprintf(record,sizeof(record),"%s.state",key);
    snprintf(metadata,sizeof(metadata),OFFLINE "/%s.json",id);
    if(lstat(metadata,&meta)||!S_ISREG(meta.st_mode)||meta.st_size<=0||meta.st_size>=4095)goto done;
    side=open(record,flags);
    if(side<0||fstat(side,&st)||!S_ISREG(st.st_mode)||st.st_size<=0||
       st.st_size>=(off_t)sizeof(state)||read(side,state,sizeof(state))!=st.st_size)goto done;
    song=cache_metadata(id);
    if(!cJSON_IsObject(song))goto done;
    const cJSON *key_id=cJSON_GetObjectItemCaseSensitive(song,"id");
    const cJSON *bytes=cJSON_GetObjectItemCaseSensitive(song,"bytes");
    if(!cJSON_IsString(key_id)||strcmp(key_id->valuestring,id)||!cJSON_IsNumber(bytes))goto done;
    audio=library_resolve(key,path,sizeof(path));
    const size_t prefix=sizeof(LIBRARY_DIR "/")-1;
    if(audio<0||strncmp(path,LIBRARY_DIR "/",prefix)||fstat(audio,&track)||
       !S_ISREG(track.st_mode)||track.st_size<=0||(uint64_t)track.st_size>CLOUD_AUDIO_MAX||
       bytes->valuedouble!=track.st_size)goto done;
    const char *name=path+prefix;
    uint32_t rate=zx_sony_cached_rate((const unsigned char *)id,strlen(id),state,(size_t)st.st_size,
                                     (const unsigned char *)name,strlen(name),(uint32_t)track.st_size,
                                     audio,sony_cached_read);
    if(!rate||!sony_cached_same(guard,&policy)||!sony_cached_same(metadata,&meta)||
       !sony_cached_same(record,&st)||!sony_cached_same(path,&track))goto done;
    /* Rust has already matched the exact RX2 basename with the probed codec. */
    out=cJSON_CreateObject();
    if(out&&cJSON_AddStringToObject(out,"name",name)&&
       cJSON_AddStringToObject(out,"codec",!strcmp(strrchr(name,'.'),".flac")?"FLAC":"MP3")&&
       cJSON_AddNumberToObject(out,"rate",rate))result=cJSON_PrintUnformatted(out);
    if(result){
        memcpy(sony_target.id,id,strlen(id)+1);
        memcpy(sony_target.path,path,strlen(path)+1);
        sony_target.file=track;sony_target.record=st;sony_target.meta=meta;
    }
done:
    cJSON_Delete(song);cJSON_Delete(out);
    if(audio>=0)close(audio);
    if(side>=0)close(side);
    close(lock);
    return result;
}
#endif
