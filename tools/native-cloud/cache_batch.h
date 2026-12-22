/* SPDX-License-Identifier: MIT. Single background lane for NetEase only.
 * Pull one page at a time. Never replace the playback queue or job0's result. */
enum cache_stage { CACHE_READY, CACHE_PAGE, CACHE_AUDIO, CACHE_PUBLISH, CACHE_MEDIA };
static struct {
    struct native_job job;
    enum cache_stage stage;
    bool running,stopping,loaded,current,preparing;
    struct cache_stream source;
    char playlist[20],path[512],quality[24],title[256];
    const char *status;
    unsigned offset,total,saved,skipped,failed,at;
    cJSON *page;
} batch;
static inline bool batch_claims_song(const char *id){
    cJSON *song=batch.running&&batch.loaded?cJSON_GetArrayItem(batch.page,batch.at):NULL;
    return song&&!strcmp(nstr(song,"id"),id);
}
static bool batch_shares_stream(void){
    return batch.running&&batch.current&&batch.stage==CACHE_READY&&!batch.source.quality&&
           native.stream.pid>0&&batch_claims_song(native.stream.arg)&&
           !strcmp(native.stream.quality,batch.quality);
}
static bool batch_manual_media(void){
    return native.paused&&batch.running&&batch.current&&batch.stage==CACHE_MEDIA;
}
static struct playback_lease batch_lock={
    .acquire="zx300_cloud_cache 15000000000",.release="zx300_cloud_cache",
    .ttl=15000,.interval=5000
};
static bool cache_page_parse(char *data){
    char *rest=NULL,*line=strtok_r(data,"\n",&rest),extra;
    unsigned offset,total;
    if(!line||sscanf(line,"page\t%6u\t%6u%c",&offset,&total,&extra)!=2||
       offset!=batch.offset||total>100000||total<offset||
       (offset&&total!=batch.total))return false;
    cJSON *page=cJSON_CreateArray();
    if(!page)return false;
    unsigned expected=total-offset<20?total-offset:20,count=0;
    while((line=strtok_r(NULL,"\n",&rest))){
        char *fields=line,*id=strsep(&fields,"\t"),*duration=strsep(&fields,"\t");
        char *title=strsep(&fields,"\t"),*artist=fields;
        if(!artist||!title||!duration||!native_id(id)||strlen(title)>240||strlen(artist)>240||
           strpbrk(artist,"\r\t")||!*duration||strlen(duration)>8||
           strspn(duration,"0123456789")!=strlen(duration)||++count>expected)goto invalid;
        cJSON *song=cJSON_CreateObject();
        if(!song||!cJSON_AddStringToObject(song,"id",id)||!cJSON_AddStringToObject(song,"name",title)||
           !cJSON_AddStringToObject(song,"artist",artist)||!cJSON_AddNumberToObject(song,"duration",atoi(duration))||
           !cJSON_AddItemToArray(page,song)){cJSON_Delete(song);goto invalid;}
    }
    batch.failed+=expected-count;
    batch.total=total;batch.page=page;batch.at=0;batch.loaded=true;
    return true;
invalid:
    cJSON_Delete(page);return false;
}
static void batch_cleanup(void){
    cache_stream_close(&batch.source);
    batch.preparing=false;
    native_remove_stream(batch.path);
    if(*batch.job.out)unlink(batch.job.out);
    if(*batch.job.err)unlink(batch.job.err);
    batch.stage=CACHE_READY;
}
static void batch_finish(const char *status){
    media_stop(MEDIA_BATCH);
    batch_cleanup();
    cJSON_Delete(batch.page);batch.page=NULL;
    batch.running=batch.stopping=false;batch.status=status;
    playback_lease_update(&batch_lock,false,now());
}
static void batch_stop(void){
    if(!batch.running)return;
    /* Let an atomic publication finish. Never SIGKILL a metadata writer. */
    if(batch.stage==CACHE_PUBLISH){batch.stopping=true;batch.status="stopping";return;}
    native_cancel(&batch.job.pid);batch_finish("cancelled");
}
static bool batch_start(const char *list){
    if(batch.running||native.clearing||native.jobs[0].pid||native_bluetooth()||
       (*list&&!native_id(list)))return false;
    char net[64];native_line(PAN_STATUS_FILE,net,sizeof(net));
    if(strcmp(net,"connected"))return false;
    memset(&batch,0,sizeof(batch));
    snprintf(batch.playlist,sizeof(batch.playlist),"%s",list);
    snprintf(batch.quality,sizeof(batch.quality),"%s",native_quality());
    batch.running=true;batch.status="reading";return true;
}
static bool batch_start_current(const char *expected){
    if(batch.running||native.clearing||native.jobs[0].pid||native_bluetooth())return false;
    cJSON *song=native_song();
    if(!song||*nstr(song,"localPath"))return false;
    const char *id=nstr(song,"id");
    if(!native_id(id)||(*expected&&strcmp(id,expected)))return false;
    cJSON *page=cJSON_CreateArray(),*copy=cJSON_Duplicate(song,true);
    if(!page||!copy||!cJSON_AddItemToArray(page,copy)){
        cJSON_Delete(copy);cJSON_Delete(page);return false;
    }
    /* Snapshot identity and quality at confirmation. Next must neither
     * retarget this request nor unlink its borrowed source. */
    memset(&batch,0,sizeof(batch));
    batch.page=page;batch.current=batch.loaded=batch.running=true;
    batch.total=1;batch.status="waiting";
    snprintf(batch.quality,sizeof(batch.quality),"%s",native_quality());
    snprintf(batch.title,sizeof(batch.title),"%s",nstr(song,"name"));
    cache_stream_borrow(&batch.source,id,batch.quality);
    return true;
}
static void batch_state(cJSON *state){
    if(!batch.status)return;
    unsigned received=0,bytes=0;
    int percent=-1;
    if(batch.running){
        const char *path=batch_shares_stream()?native.stream_path:batch.stage==CACHE_AUDIO?batch.path:"";
        if(*path){
            int progress=native_stream_progress(path,&received,&bytes);
            if((progress==0||progress==1)&&bytes&&received<=bytes)
                percent=(int)((uint64_t)received*100/bytes);
        }else if(batch.source.quality||batch.stage==CACHE_PUBLISH||batch.stage==CACHE_MEDIA){
            received=bytes=batch.source.bytes;percent=100;
        }
    }
    cJSON *j=cJSON_AddObjectToObject(state,"batch");
    cJSON_AddStringToObject(j,"playlist",batch.playlist);
    cJSON_AddStringToObject(j,"quality",batch.quality);
    cJSON_AddStringToObject(j,"title",batch.title);
    cJSON_AddStringToObject(j,"status",batch.status);
    cJSON_AddBoolToObject(j,"running",batch.running);
    cJSON_AddBoolToObject(j,"current",batch.current);
    cJSON_AddNumberToObject(j,"received",received);
    cJSON_AddNumberToObject(j,"bytes",bytes);
    cJSON_AddNumberToObject(j,"percent",percent);
    cJSON_AddNumberToObject(j,"total",batch.total);
    cJSON_AddNumberToObject(j,"saved",batch.saved);
    cJSON_AddNumberToObject(j,"skipped",batch.skipped);
    cJSON_AddNumberToObject(j,"failed",batch.failed);
}
static bool batch_read_page(void){
    char arg[64];
    if(*batch.playlist)snprintf(arg,sizeof(arg),"%s:%u",batch.playlist,batch.offset);
    else snprintf(arg,sizeof(arg),"%u",batch.offset);
    snprintf(batch.job.out,sizeof(batch.job.out),NROOT "/batch.out");
    snprintf(batch.job.err,sizeof(batch.job.err),NROOT "/batch.err");
    batch.job.pid=native_spawn(BASE "/network/worker.sh",*batch.playlist?"ui-playlist":"ui-favorites",
                               arg,batch.job.out,batch.job.err);
    if(batch.job.pid<1){batch.job.pid=0;return false;}
    batch.stage=CACHE_PAGE;batch.status="reading";return true;
}
static bool batch_publish(void){
    cJSON *song=cJSON_GetArrayItem(batch.page,batch.at);
    if(!song||!batch.source.quality)return false;
    pid_t child=fork();
    if(child<0)return false;
    if(!child){
        int fd=batch.source.fd;
        cJSON_DeleteItemFromObjectCaseSensitive(song,"quality");
        if(!cJSON_AddItemToObject(song,"quality",batch.source.quality))_exit(1);
        /* Recheck after acquiring the same lock used by foreground saves. */
        if(!cache_directory())_exit(1);
        int lock=open(OFFLINE "/.write.lock",O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC,0600);
        if(lock<0||flock(lock,LOCK_EX))_exit(1);
        if(cache_matches(nstr(song,"id"),batch.quality))_exit(2);
        bool ok=cache_commit_unlocked(fd,song,batch.source.bytes);
        close(lock);close(fd);_exit(ok?0:1);
    }
    batch.stage=CACHE_PUBLISH;batch.status="saving";batch.job.pid=child;
    return true;
}
/* Give embedded artwork and adjacent lyrics one opportunity before tagging.
 * Missing media must not turn a good audio file into a failed song. */
static void batch_prepare(void){
    const char *id=nstr(cJSON_GetArrayItem(batch.page,batch.at),"id");
    if(!batch.source.quality&&!cache_stream_open(&batch.source,batch.path,id,batch.quality)){
        batch_finish("storage");return;
    }
    if(media_offer(id,MEDIA_BATCH)){
        batch.preparing=true;batch.stage=CACHE_MEDIA;batch.status="media";return;
    }
    if(!batch_publish())batch_finish("storage");
}
/* Count audio only. Finish the playlist after the final companion attempts.
 * Tracks already saved by playback take the same path without redownloading. */
static void batch_companions(void){
    cJSON *song=cJSON_GetArrayItem(batch.page,batch.at);
    if(media_offer(nstr(song,"id"),MEDIA_BATCH)){
        batch.stage=CACHE_MEDIA;batch.status="media";
        snprintf(batch.title,sizeof(batch.title),"%s",nstr(song,"name"));
    }else batch.at++;
}
static void batch_tick(void){
    if(!batch.running)return;
    /* Let an existing download finish. Cancelling on each pressure transition
     * would throw away a nearly complete track and start it again from zero. */
    bool low=native_memory_busy();
    bool share=batch_shares_stream();
    playback_lease_update(&batch_lock,!low||share||batch.job.pid||
                          (batch.stage==CACHE_MEDIA&&media.pid),now());
    bool yield=!(batch.current&&native.paused)&&(native.waiting||native.buffering||
               native.stream.pid||native.prefetch.pid||native.download_recovering||native.output_resume);
    if(batch.stage!=CACHE_PUBLISH){
        if(!native.active||native_bluetooth()||strcmp(native_quality(),batch.quality)){batch_stop();return;}
        if(share){batch.status="downloading";return;}
        if(yield&&batch.stage==CACHE_AUDIO){
            native_cancel(&batch.job.pid);batch_cleanup();
        }
    }
    if(batch.stage==CACHE_MEDIA){
        const char *id=nstr(cJSON_GetArrayItem(batch.page,batch.at),"id");
        if(media_waiting(id,MEDIA_ART|MEDIA_LRC)){
            batch.status=low&&!media.pid?"memory":yield?"waiting":"media";return;
        }
        if(batch.preparing){
            if(low){batch.status="memory";return;}
            batch.preparing=false;
            if(!batch_publish())batch_finish("storage");
            return;
        }
        batch.stage=CACHE_READY;batch.at++;
    }
    if(batch.job.pid){
        int status=0;pid_t done=native_poll_child(batch.job.pid,&status);
        if(!done)return;
        batch.job.pid=0;
        int result=done>0&&WIFEXITED(status)?WEXITSTATUS(status):-1;
        if(batch.stage==CACHE_PAGE){
            char data[12288];native_read(batch.job.out,data,sizeof(data));
            if(result||!cache_page_parse(data)){batch_finish("list-error");return;}
        }else{
            if(batch.stage==CACHE_AUDIO){
                if(!result){batch_prepare();return;}
                char error[512];native_read(batch.job.err,error,sizeof(error));
                if(strstr(error,"insufficient_cache_space")){batch_finish("space");return;}
                if(strstr(error,"download_retryable=1")||strstr(error,"login_required")){
                    batch_finish("network");return;
                }
                batch.failed++;
            }else if(result==2)batch.skipped++;
            else if(result){batch_finish("storage");return;}
            else batch.saved++;
            batch.at++;
        }
        batch_cleanup();
        if(batch.stopping){batch_finish("cancelled");return;}
    }
    if(batch.loaded&&batch.at>=(unsigned)cJSON_GetArraySize(batch.page)){
        cJSON_Delete(batch.page);batch.page=NULL;batch.loaded=false;
        batch.offset+=20;
        if(batch.offset>=batch.total){batch_finish("done");return;}
    }
    if(low||(yield&&!batch.source.quality)){batch.status=low?"memory":"waiting";return;}
    char network[64];native_line(PAN_STATUS_FILE,network,sizeof(network));
    if(!batch.loaded){
        if(strcmp(network,"connected")){batch_finish("network");return;}
        if(!batch_read_page())batch_finish("list-error");
        return;
    }
    cJSON *song=cJSON_GetArrayItem(batch.page,batch.at);
    const char *id=nstr(song,"id");
    if(cache_matches(id,batch.quality)){
        cache_stream_close(&batch.source);batch.skipped++;batch_companions();return;
    }
    if(cache_to_card&&!cache_card_ready()){batch_finish("storage");return;}
    snprintf(batch.title,sizeof(batch.title),"%s",nstr(song,"name"));
    if(batch.source.quality||cache_stream_borrow(&batch.source,id,batch.quality)){
        batch_prepare();return;
    }
    if(strcmp(network,"connected")){batch_finish("network");return;}
    if(!native_start_stream(&batch.job,batch.path,sizeof(batch.path),id,"batch")){
        batch_finish("network");return;
    }
    batch.stage=CACHE_AUDIO;batch.status="downloading";
}
