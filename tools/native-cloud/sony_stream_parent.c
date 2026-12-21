/* SPDX-License-Identifier: MIT. Private pipes, one live download per reader. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <stdio.h>
#include <string.h>
#include "sony_stream_parent.h"
#include "sony_stream_probe.h"

static bool sp_source_ok(const struct sp_source *s){
    if(!s||!s->song_id||!s->announcement||!s->path||s->producer_pid<=1||
       !sony_feed_name(s->path)||s->song_id[0]=='0')return false;
    size_t n=strspn(s->song_id,"0123456789");
    if(!n||n>18||s->song_id[n])return false;
    char leaf[64];
    int k=snprintf(leaf,sizeof(leaf),"stream-%s-%d.mp3",s->song_id,s->producer_pid);
    return k>0&&(size_t)k<sizeof(leaf)&&
        !strcmp(s->path+sizeof(SONY_FEED_ROOT),leaf)&&
        !strncmp(s->announcement,"/CloudMusic/",12)&&!strcmp(s->announcement+12,leaf);
}

static bool sp_exclusive(const struct sp_selection *view,const struct sp_source *s){
    return view&&view->storage_local&&view->released&&view->matches==1&&sp_source_ok(s)&&
           (view->wired==ZX_SONY_STEREO35||view->wired==ZX_SONY_BALANCED44)&&
           view->wired==s->grant.output;
}

/* One read can split a row or return many rows. Never carry a previous
 * sample's attribution into the next tick or treat a partial row as EOF. */
static uint32_t sp_request_tid(const char *row,size_t n){
    if(n<8||memcmp(row,"sample ",7))return 0;
    size_t i=7;
    for(unsigned column=0;column<5;column++){
        size_t start=i;uint64_t value=0;
        while(i<n&&row[i]>='0'&&row[i]<='9'){
            unsigned d=(unsigned)(row[i++]-'0');
            if(value>(UINT64_MAX-d)/10||i-start>20)return 0;
            value=value*10+d;
        }
        if(i==start||i>=n||row[i++]!=' ')return 0;
        if(column==4&&value>1&&value<=UINT32_MAX)return (uint32_t)value;
    }
    return 0;
}
static int sp_frame(struct sp_parent *p,uint64_t now,const struct zx_sony_transport *obs,
                    struct zx_sony_event *out){
    memset(out,0,sizeof(*out));
    char *end=memchr(p->row,'\n',p->used);
    if(!end)return p->used>=sizeof(p->row)-1?ZX_SONY_INVALID:SP_WAIT;
    size_t n=(size_t)(end-p->row)+1;
    struct zx_sony_transport local;
    if(obs&&p->attribute){
        local=*obs;local.tid=sp_request_tid(p->row,n);local.pid=0;local.incarnation=0;
        local.reader=local.tid?p->attribute(local.tid,&local.pid,&local.incarnation):ZX_SONY_UNKNOWN;
        obs=&local;
    }
    uint32_t phase=zx_sony_worker_phase(&p->worker);
    int result=(int)zx_sony_worker_line(&p->worker,now,p->row,n,obs,out);
    sd_inc(&p->diagnostic.frames);
    p->diagnostic.last_phase=zx_sony_worker_phase(&p->worker);
    p->diagnostic.observed_at=now;
    if(result==ZX_SONY_INVALID){
        sd_inc(&p->diagnostic.invalid_frames);
        sd_note(&p->diagnostic,SD_INVALID_FRAME,phase,0,now);
    }
    /* A reader cannot promote a partial producer to a complete one.
     * Likewise a cache descriptor cannot provide streaming evidence. */
    if(((result==ZX_SONY_FILE_EVIDENCE||result==ZX_SONY_SHARED_FILE_PCM)&&!p->finalized)||
       ((result==ZX_SONY_EVIDENCE||result==ZX_SONY_SHARED_PCM)&&(p->fixed||p->finalized))){
        memset(out,0,sizeof(*out));result=ZX_SONY_SAMPLE;
    }
    p->used-=n;
    memmove(p->row,p->row+n,p->used);
    if(result==ZX_SONY_READY)p->ready=true;
    if(result==ZX_SONY_ARMED)p->armed=true;
    if(result!=ZX_SONY_INVALID)p->last=now;
    return result;
}

#ifdef __linux__
#include <signal.h>
#include <unistd.h>
#include <sys/wait.h>

static void sp_close(int *fd){
    if(*fd>=0)close(*fd);
    *fd=-1;
}
static bool sp_pipe(int pair[2]){
    if(pipe2(pair,O_CLOEXEC)<0)return false;
    if(pair[0]<=2||pair[1]<=2||fcntl(pair[0],F_SETFL,O_NONBLOCK)<0){
        sp_close(pair);sp_close(pair+1);return false;
    }
    return true;
}
static void sp_cancel(struct sp_parent *p,uint64_t now,uint32_t reason,int error){
    if(p->failed)return;
    sd_note(&p->diagnostic,reason,zx_sony_worker_phase(&p->worker),error,now);
    p->failed=true;p->failure_at=now;
    sp_close(&p->control); /* reader observes EOF and performs emergency detach */
    sp_close(&p->events);
}

static bool sp_file_source(const struct sp_source *s){
    return s&&s->song_id&&s->song_id[0]&&s->song_id[0]!='0'&&strlen(s->song_id)<=18&&
        strspn(s->song_id,"0123456789")==strlen(s->song_id)&&!s->producer_pid&&!s->announcement&&
        !s->path&&s->grant.total>16384&&s->grant.file;
}
static bool sp_launch(struct sp_parent *p,const char *reader,const struct sp_source *s,uint64_t now,bool staged,bool catalog,int fd){
    struct sigaction sa;
    bool fixed=fd>=0;
    if(!p||p->active||!reader||reader[0]!='/'||!now||
       (fixed?(!catalog||!staged||!sp_file_source(s)):!sp_source_ok(s))||
       sigaction(SIGPIPE,NULL,&sa)||sa.sa_handler!=SIG_IGN){
        if(p&&!p->active)sd_note(&p->diagnostic,SD_START_ARGUMENT,0,0,now);
        return false;
    }
    memset(&p->diagnostic,0,sizeof(p->diagnostic));
    struct sony_feed feed;
#ifdef ZX_SONY_CATALOG_LAB
    if(fixed){
        if(!sony_feed_fixed(&feed,fd,s->grant.total)){
            sd_note(&p->diagnostic,SD_SOURCE_OPEN,0,0,now);return false;
        }
    }else
#endif
    if(!sony_feed_open(&feed,s->path,s->grant.total)){
        sd_note(&p->diagnostic,SD_SOURCE_OPEN,0,0,now);return false;
    }
    int in[2]={-1,-1},out[2]={-1,-1};
    struct stat st,tool;
    char size[16],dev[32],ino[32];
    const char *format=s->grant.codec==ZX_SONY_FLAC?"flac":"mp3";
    long top=sysconf(_SC_OPEN_MAX);
    struct sony_feed_job job={.total=feed.total,.bound=true,.flac=s->grant.codec==ZX_SONY_FLAC};
    if((!fixed&&(!feed.mapped||feed.verified||feed.prefix<16384||feed.prefix>=feed.total))||
       !sony_feed_codec(&feed,&job)||s->grant.audio_start==UINT32_MAX||
       sp_audio_start(&feed,s->grant.codec)!=s->grant.audio_start){
        sd_note(&p->diagnostic,SD_SOURCE_HEADER,0,0,now);goto fail;
    }
    if(fstat(feed.fd,&st)||!st.st_dev||!st.st_ino||(fixed&&st.st_ino!=s->grant.file)){
        sd_note(&p->diagnostic,SD_SOURCE_IDENTITY,0,0,now);goto fail;
    }
    if(lstat(reader,&tool)||!S_ISREG(tool.st_mode)||tool.st_uid!=geteuid()||
       (tool.st_mode&0022)||!(tool.st_mode&S_IXUSR)){
        sd_note(&p->diagnostic,SD_HELPER_IDENTITY,0,0,now);goto fail;
    }
    if(top<3||top>65536||!sp_pipe(in)||!sp_pipe(out)){
        sd_note(&p->diagnostic,SD_PIPE_SETUP,0,0,now);goto fail;
    }
    snprintf(size,sizeof(size),"%u",feed.total);
    snprintf(dev,sizeof(dev),"%llu",(unsigned long long)st.st_dev);
    snprintf(ino,sizeof(ino),"%llu",(unsigned long long)st.st_ino);
    char *const args[]={(char *)reader,feed.path,size,(char *)format,dev,ino,catalog?"catalog":staged?"stage":NULL,NULL};
    char *const env[]={NULL};
    memset(p,0,sizeof(*p));
    p->issued=s->grant.issued_ms;p->staged=staged;
    p->fixed=p->finalized=fixed;
    strcpy(p->leaf,fixed?s->song_id:s->path+sizeof(SONY_FEED_ROOT));
    if(!(catalog?zx_sony_worker_catalog:staged?zx_sony_worker_stage:zx_sony_worker_init)(&p->worker,&s->grant,now)){
        sd_note(&p->diagnostic,SD_WORKER_INIT,0,0,now);goto fail;
    }
    pid_t pid=fork();
    if(pid<0){sd_note(&p->diagnostic,SD_FORK,zx_sony_worker_phase(&p->worker),errno,now);zx_sony_worker_finish(&p->worker,-1);goto fail;}
    if(!pid){
        if(dup2(in[0],0)<0||dup2(out[1],1)<0)_exit(126);
        if(fixed&&dup2(feed.fd,3)<0)_exit(126);
        for(int i=fixed?4:3;i<top;i++)close(i);
        execve(reader,args,env);
        _exit(127);
    }
    sp_close(in);sp_close(out+1);
    p->active=true;p->pid=pid;p->last=now;p->pin=feed.fd;
    p->diagnostic.last_phase=zx_sony_worker_phase(&p->worker);p->diagnostic.observed_at=now;
    p->control=in[1];p->events=out[0];
    return true;
fail:
    sp_close(in);sp_close(in+1);sp_close(out);sp_close(out+1);
    sony_feed_close(&feed);
    return false;
}
bool sp_start(struct sp_parent *p,const char *reader,const struct sp_source *s,uint64_t now){
    return sp_launch(p,reader,s,now,false,false,-1);
}
bool sp_stage(struct sp_parent *p,const char *reader,const struct sp_source *s,uint64_t now){
    return sp_launch(p,reader,s,now,true,false,-1);
}
#ifdef ZX_SONY_CATALOG_LAB
bool sp_catalog(struct sp_parent *p,const char *reader,const struct sp_source *s,
                const struct sp_selection *idle,uint64_t now){
    if(!s||!idle||idle->matches||!idle->storage_local||!idle->released||
       (idle->wired!=ZX_SONY_STEREO35&&idle->wired!=ZX_SONY_BALANCED44)||
       idle->wired!=s->grant.output)return false;
    return sp_launch(p,reader,s,now,true,true,-1);
}
bool sp_catalog_file(struct sp_parent *p,const char *reader,const struct sp_source *s,
                     const struct sp_selection *idle,uint64_t now,int fd){
    if(fd<0||!s||!idle||idle->matches||!idle->storage_local||!idle->released||
       (idle->wired!=ZX_SONY_STEREO35&&idle->wired!=ZX_SONY_BALANCED44)||
       idle->wired!=s->grant.output)return false;
    return sp_launch(p,reader,s,now,true,true,fd);
}
#endif
static bool sp_current(struct sp_parent *p,const struct sp_source *s,const struct sp_selection *view){
    struct stat st;
    bool valid=false;
#ifdef ZX_SONY_CATALOG_LAB
    if(p->fixed){
        struct sony_feed feed;
        if(!p->finalized||!sp_file_source(s)||strcmp(s->song_id,p->leaf)||!view||
           !view->storage_local||!view->released||view->matches!=1||view->wired!=s->grant.output||
           !sony_feed_fixed(&feed,p->pin,s->grant.total))return false;
        valid=feed.pinned.st_ino==s->grant.file&&sp_same_audio(&feed,&s->grant);
        sony_feed_close(&feed);return valid;
    }
#endif
    if(sp_exclusive(view,s)&&!strcmp(p->leaf,s->path+sizeof(SONY_FEED_ROOT))&&
       !fstat(p->pin,&st)&&S_ISREG(st.st_mode)){
        struct sony_feed feed;
        struct sony_feed_job job={.total=s->grant.total,.bound=true,
            .dev=st.st_dev,.ino=st.st_ino,.flac=s->grant.codec==ZX_SONY_FLAC};
#ifdef ZX_SONY_CATALOG_LAB
        if(p->finalized){
            if(!sony_feed_pin(&feed,s->path,job.total,&job))return false;
            bool verified=feed.verified&&feed.length==job.total&&st.st_ino==s->grant.file;
            sony_feed_close(&feed);
            if(!verified||!sony_feed_fixed(&feed,p->pin,job.total))return false;
            valid=sp_same_audio(&feed,&s->grant);
            sony_feed_close(&feed);return valid;
        }
#endif
        if(sony_feed_open_job(&feed,s->path,&job)){
            valid=sp_same_audio(&feed,&s->grant);
            sony_feed_close(&feed);
        }
    }
    return valid;
}
bool sp_take(struct sp_parent *p,const struct sp_source *s,const struct sp_selection *view,uint64_t now){
    if(!p||!p->active||!p->staged||!p->armed||p->stop_pending||p->draining||p->failed||p->eof)return false;
    p->armed=false;
    if(!sp_current(p,s,view)||!zx_sony_worker_take(&p->worker,now,&s->grant,&view->readback)){
        sd_note(&p->diagnostic,SD_TAKE_REJECTED,zx_sony_worker_phase(&p->worker),0,now);
        sp_stop(p,now);
        return false;
    }
    p->ready=true;
    return true;
}
bool sp_bind(struct sp_parent *p,const struct sp_source *s,const struct sp_selection *view,uint64_t now){
    if(!p||!p->active||!p->staged||p->binding||p->stop_pending||p->draining||p->failed||p->eof)return false;
    if(!sp_current(p,s,view)||zx_sony_worker_bind(&p->worker,now,&s->grant,&view->readback)!='A'){
        sd_note(&p->diagnostic,SD_BIND_REJECTED,zx_sony_worker_phase(&p->worker),0,now);
        sp_stop(p,now);
        return false;
    }
    p->binding=true;
    ssize_t k;
    do{k=write(p->control,"A",1);}while(k<0&&errno==EINTR);
    if(k!=1){sp_cancel(p,now,SD_CONTROL_WRITE,k<0?errno:0);return false;}
    return true;
}
bool sp_stop(struct sp_parent *p,uint64_t now){
    if(!p||!p->active||p->failed||p->draining)return false;
    if(p->stop_pending&&now>=p->last&&now>=p->issued&&now-p->issued<5000)return false;
    sd_inc(&p->diagnostic.drain_requests);
    uint32_t phase=zx_sony_worker_phase(&p->worker);
    if(phase==1){
        if(now<p->last||now<p->issued){sp_cancel(p,now,SD_CLOCK_BACKWARD,0);return false;}
        if(now-p->issued>=5000){sp_cancel(p,now,SD_GRANT_EXPIRED,0);return false;}
        p->stop_pending=true;p->ready=false;p->armed=false;
        sd_note(&p->diagnostic,SD_DRAIN_DEFERRED,phase,0,now);
        return true;
    }
    uint8_t byte=(uint8_t)zx_sony_worker_drain(&p->worker);
    if(byte!='D'||now<p->last){
        sp_cancel(p,now,now<p->last?SD_CLOCK_BACKWARD:phase==1?SD_DRAIN_STARTING:SD_DRAIN_REJECTED,0);
        return false;
    }
    ssize_t k;
    do{k=write(p->control,&byte,1);}while(k<0&&errno==EINTR);
    if(k!=1){sp_cancel(p,now,SD_CONTROL_WRITE,k<0?errno:0);return false;}
    sd_inc(&p->diagnostic.drain_writes);
    p->draining=true;p->ready=false;p->armed=false;p->drain_at=now;
    return true;
}
int sp_step(struct sp_parent *p,uint64_t now,const struct zx_sony_transport *obs,
            struct zx_sony_event *out){
    if(!out)return SP_FAILED;
    memset(out,0,sizeof(*out));
    if(!p||!p->active)return SP_FAILED;
    if(p->stop_pending&&(now<p->issued||now-p->issued>=5000))
        sp_cancel(p,now,now<p->issued?SD_CLOCK_BACKWARD:SD_GRANT_EXPIRED,0);
    if(p->staged&&!p->ready&&!p->draining&&!p->failed&&now>=p->issued&&now-p->issued>=5000)
    {
        sd_note(&p->diagnostic,SD_GRANT_EXPIRED,zx_sony_worker_phase(&p->worker),0,now);
        sp_stop(p,now);
    }
    if(now<p->last||now-p->last>5000||
       (p->draining&&(now<p->drain_at||now-p->drain_at>62000)))
        sp_cancel(p,now,now<p->last||(p->draining&&now<p->drain_at)?SD_CLOCK_BACKWARD:
            now-p->last>5000?SD_HEARTBEAT_TIMEOUT:SD_DRAIN_TIMEOUT,0);
    if(!p->failed&&!p->eof){
        if(!memchr(p->row,'\n',p->used)){
            ssize_t k=read(p->events,p->row+p->used,sizeof(p->row)-p->used);
            if(k>0)p->used+=(size_t)k;
            else if(!k){p->eof=true;sd_inc(&p->diagnostic.eofs);p->diagnostic.observed_at=now;}
            else if(errno!=EAGAIN&&errno!=EINTR)sp_cancel(p,now,SD_EVENT_READ,errno);
        }
        if(!p->failed){
            int r=sp_frame(p,now,obs,out);
            if(r==ZX_SONY_INVALID||(p->eof&&p->used))
                sp_cancel(p,now,r==ZX_SONY_INVALID?SD_INVALID_FRAME:SD_TRUNCATED_EOF,0);
            else if(p->stop_pending&&(r==ZX_SONY_READY||r==ZX_SONY_CANDIDATE)){
                /* The original Rust parser has validated the source, path,
                 * format and lease. Do not expose this candidate to an indexer.
                 * This owner is serialized: clearing pending and sending D
                 * cannot interleave with bind/take or a UI request. */
                p->stop_pending=false;p->ready=false;p->armed=false;
                memset(out,0,sizeof(*out));
                if(sp_stop(p,now)&&!p->eof)return SP_WAIT;
            }else if(!p->eof)return r;
        }
    }
    int status=0;
    pid_t got=waitpid(p->pid,&status,WNOHANG);
    if(!got||(got<0&&errno==EINTR)){
        if(!got&&p->failed&&!p->killed&&now>=p->failure_at&&now-p->failure_at>2500){
            sd_note(&p->diagnostic,SD_FORCED_KILL,zx_sony_worker_phase(&p->worker),0,now);
            kill(p->pid,SIGKILL);p->killed=true;
        }
        return SP_WAIT;
    }
    if(got==p->pid&&WIFEXITED(status)){
        sd_exit(&p->diagnostic,SD_EXIT_NORMAL,WEXITSTATUS(status),now);
        if(WEXITSTATUS(status))sd_note(&p->diagnostic,SD_EXIT_NONZERO,zx_sony_worker_phase(&p->worker),0,now);
    }else if(got==p->pid&&WIFSIGNALED(status)){
        sd_exit(&p->diagnostic,SD_EXIT_SIGNALED,WTERMSIG(status),now);
        sd_note(&p->diagnostic,SD_EXIT_SIGNAL,zx_sony_worker_phase(&p->worker),0,now);
    }else{
        sd_exit(&p->diagnostic,SD_EXIT_UNREAPED,0,now);
        sd_note(&p->diagnostic,SD_WAITPID,zx_sony_worker_phase(&p->worker),got<0?errno:0,now);
    }
    int code=got==p->pid&&!p->failed&&p->eof&&WIFEXITED(status)?WEXITSTATUS(status):-1;
    sp_close(&p->control);sp_close(&p->events);sp_close(&p->pin);
    p->active=false;
    uint32_t phase=zx_sony_worker_phase(&p->worker);
    bool clean=zx_sony_worker_finish(&p->worker,code)==1;
    p->diagnostic.finish_known=1;p->diagnostic.finish_clean=clean;
    if(!clean)sd_note(&p->diagnostic,SD_RELEASE_UNACKNOWLEDGED,phase,0,now);
    return clean?SP_CLEAN:SP_FAILED;
}
#endif
