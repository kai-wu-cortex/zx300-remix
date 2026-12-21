/* SPDX-License-Identifier: MIT. Single owner (launcher loop). Neither the
 * UI nor network data chooses a binary, mount path or database identifier. */
#ifndef ZX_SONY_CATALOG_CONTROLLER_H
#define ZX_SONY_CATALOG_CONTROLLER_H
#include "sony_catalog_channel.h"
#include "sony_catalog_handoff.h"
#include <sys/socket.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <errno.h>
#include <signal.h>
#include <unistd.h>
struct sc_control {
    struct sp_parent pipe;
    struct sd_diagnostic diagnostic;
    struct sc_slot slot;
    struct sc_request request;
    struct sc_report last;
    struct sc_observation current;
    int index_pid,channel;
    uint64_t closing;
    bool scanning,terminal,failed;
};
/* The caller updates the route/idle evidence every tick, including after
 * the grant. Even a single change while navigating invalidates this attempt. */
static inline bool sc_read(void *owner,struct sc_observation *out){
    struct sc_control *c=owner;
    if(!c||!c->last.entry||c->closing||c->failed||c->terminal||c->slot.revoked||
       c->pipe.stop_pending||c->pipe.draining||c->pipe.failed)return false;
    *out=c->current;
    return true;
}
static inline void sc_close_index(struct sc_control *c,uint64_t t){
    if(!c->scanning)return;
    if(!c->closing){
        close(c->channel);
        c->channel=-1;c->closing=t;
    }
    int status=0;
    pid_t result=waitpid(c->index_pid,&status,WNOHANG);
    if(result==c->index_pid||(result<0&&errno==ECHILD)){
        if(result==c->index_pid&&WIFEXITED(status)){
            sd_exit(&c->diagnostic,SD_EXIT_NORMAL,WEXITSTATUS(status),t);
            if(WEXITSTATUS(status))sd_note(&c->diagnostic,SD_EXIT_NONZERO,0,0,t);
        }else if(result==c->index_pid&&WIFSIGNALED(status)){
            sd_exit(&c->diagnostic,SD_EXIT_SIGNALED,WTERMSIG(status),t);
            sd_note(&c->diagnostic,SD_EXIT_SIGNAL,0,0,t);
        }else{
            sd_exit(&c->diagnostic,SD_EXIT_UNREAPED,0,t);
            sd_note(&c->diagnostic,SD_WAITPID,0,result<0?errno:0,t);
        }
        if(result<0||!WIFEXITED(status)||WEXITSTATUS(status))c->failed=true;
        c->index_pid=0;c->scanning=false;
    }else if(t>=c->closing&&t-c->closing>=2500){
        sd_note(&c->diagnostic,SD_FORCED_KILL,0,0,t);
        kill(c->index_pid,SIGKILL);
        c->failed=true;
    }
}
static inline bool sc_index(struct sc_control *c,const char *exe,const char *path,uint64_t t){
    struct stat tool;
    const struct zx_sony_approval *g=&c->current.source.grant;
    const char prefix[]="/contents/MUSIC/";
    if(!exe||exe[0]!='/'||!path||c->scanning||c->request.ticket||c->slot.revoked||
       c->pipe.stop_pending||c->pipe.draining||c->pipe.failed||
       strncmp(path,prefix,sizeof(prefix)-1)||strlen(path)<sizeof(prefix)-1+15||
       strcmp(path+sizeof(prefix)-1+15,g->codec==ZX_SONY_FLAC?"/track.flac":"/track.mp3")||
       lstat(exe,&tool)||!S_ISREG(tool.st_mode)||tool.st_uid!=geteuid()||
       (tool.st_mode&0022)||!(tool.st_mode&S_IXUSR)){
        sd_note(&c->diagnostic,SD_INDEX_ARGUMENT,0,0,t);return false;
    }
    struct sc_request q={g->ticket,g->issued_ms,g->total,g->codec,{0}};
    memcpy(q.folder,path+sizeof(prefix)-1,15);
    if(!sc_request_ok(&q,t)){sd_note(&c->diagnostic,SD_INDEX_REQUEST,0,0,t);return false;}
    int pair[2];
    long top=sysconf(_SC_OPEN_MAX);
    if(top<4||top>65536||socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0,pair)){
        sd_note(&c->diagnostic,SD_INDEX_CHANNEL,0,0,t);return false;
    }
    /* Queue the sole request before exec. The worker never waits for an
     * instruction string and can never scan a second path. */
    if(pair[0]<3||pair[1]<=3||send(pair[0],&q,sizeof(q),MSG_NOSIGNAL)!=sizeof(q)){
        sd_note(&c->diagnostic,SD_INDEX_SEND,0,0,t);
        close(pair[0]);close(pair[1]);return false;
    }
    pid_t owner=getpid(),pid=fork();
    if(pid<0){sd_note(&c->diagnostic,SD_INDEX_FORK,0,errno,t);close(pair[0]);close(pair[1]);return false;}
    if(!pid){
        if(prctl(PR_SET_PDEATHSIG,SIGKILL)||getppid()!=owner||dup2(pair[1],3)!=3)_exit(126);
        for(int i=4;i<top;++i)close(i);
        char *const env[]={"LD_LIBRARY_PATH=/system/vendor/sony/lib:/lib:/system/lib:/usr/lib",NULL};
        char *const args[]={"sony-catalog-indexer",NULL};
        execve(exe,args,env);_exit(127);
    }
    close(pair[1]);
    c->request=q;c->index_pid=pid;c->channel=pair[0];c->scanning=true;
    return true;
}
static inline bool sc_receive(struct sc_control *c,uint64_t t){
    if(!c->scanning||c->closing)return false;
    for(int i=0;i<5;i++){
        struct sc_report row={0};
        ssize_t n=recv(c->channel,&row,sizeof(row),MSG_DONTWAIT|MSG_TRUNC);
        if(n<0&&(errno==EAGAIN||errno==EWOULDBLOCK))break;
        /* The queue can receive a report between tick sampling and recv. */
        if(n!=sizeof(row)||!sc_report_ok(&c->request,&c->last,&row,sc_clock())){
            if(n==0)sd_inc(&c->diagnostic.eofs);
            sd_note(&c->diagnostic,n==0?SD_INDEX_EOF:n<0?SD_INDEX_RECV:SD_INDEX_REPORT,0,n<0?errno:0,t);
            return false;
        }
        sd_inc(&c->diagnostic.frames);c->diagnostic.observed_at=t;
        if(row.at>t)t=row.at;
        c->last=row;
        c->current.revision=row.revision;c->current.observed_ms=row.at;
        c->current.source.grant.entry=row.entry;
        c->current.source.grant.tracks=c->current.source.grant.track=1;
        c->current.view.matches=1;
    }
    if(!c->last.entry)return true;
    if(!c->slot.bound_revision){
        bool ok=sc_transition(&c->slot,&c->pipe,ZX_SONY_CANDIDATE,c,sc_read,t);
        if(!ok)sd_note(&c->diagnostic,SD_INDEX_TRANSITION,0,0,t);
        return ok;
    }
    bool fresh=t>=c->last.at&&t-c->last.at<=350;
    if(!fresh)sd_note(&c->diagnostic,SD_INDEX_STALE,0,0,t);
    return fresh;
}
static inline void sc_drain(struct sc_control *c,uint64_t t){
    c->slot.revoked=true;
    sc_close_index(c,t);
    if(c->pipe.active&&!c->pipe.failed&&!c->pipe.draining)sp_stop(&c->pipe,t);
}
/* One bounded loop per heartbeat. The reader, not the processor running
 * this loop, owns all filesystem callbacks and waits for missing blocks. */
static inline int sc_poll(struct sc_control *c,const char *indexer,uint64_t t,
                          const struct zx_sony_transport *clock,struct zx_sony_event *out){
    struct sp_parent *p=&c->pipe;
    memset(out,0,sizeof(*out));
    if(c->slot.revoked||p->failed||p->draining)sc_drain(c,t);
    else if(c->slot.consumed)sc_close_index(c,t);
    else if(c->scanning&&!sc_receive(c,t))sc_drain(c,t);
    if(c->terminal)return c->scanning?SP_WAIT:c->failed?SP_FAILED:SP_CLEAN;
    if(c->last.at>t)t=c->last.at;
    int r=sp_step(p,t,clock,out);
    if(r==SP_FAILED||r==SP_CLEAN){
        c->terminal=true;
        if(r==SP_FAILED)c->failed=true;
        sc_close_index(c,t);
        return c->scanning?SP_WAIT:c->failed?SP_FAILED:SP_CLEAN;
    }
    /* A revoked attempt may still receive its first valid READY on this
     * tick. Never start an indexer or offer a grant from that observation. */
    if((c->slot.revoked||p->stop_pending||p->draining||p->failed)&&
       (r==ZX_SONY_READY||r==ZX_SONY_CANDIDATE||r==ZX_SONY_ARMED)){
        memset(out,0,sizeof(*out));return SP_WAIT;
    }
    if(r==ZX_SONY_CANDIDATE){
        if(!zx_sony_worker_node(&p->worker,t,&c->current.view.readback)||
           strcmp(c->current.view.readback.uri,out->path)||!sc_index(c,indexer,out->path,t)){
            if(!c->diagnostic.first_reason)sd_note(&c->diagnostic,SD_INDEX_CANDIDATE,0,0,t);
            sc_drain(c,t);
        }
    }else if(r==ZX_SONY_ARMED&&!sc_transition(&c->slot,p,r,c,sc_read,t)){
        sd_note(&c->diagnostic,SD_INDEX_TRANSITION,0,0,t);sc_drain(c,t);
    }
    return r;
}
#endif
