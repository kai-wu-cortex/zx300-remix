/* SPDX-License-Identifier: MIT. One decoder generation, no OS or UI dependencies. */
#ifndef ZX_PLAYBACK_SESSION_H
#define ZX_PLAYBACK_SESSION_H
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>

enum playback_phase {
    PB_IDLE, PB_STARTING, PB_PLAYING, PB_BUFFERING, PB_PAUSED,
    PB_RECOVERING, PB_SWITCHING, PB_FAILED, PB_ENDED
};
enum playback_command { PB_SEEK, PB_VOLUME, PB_PAUSE };
enum playback_delivery { PB_SENT, PB_BLOCKED, PB_BROKEN };
enum {
    PB_CONTROL_TIMEOUT=6000, PB_START_TIMEOUT=60000, PB_START_LIMIT=180000,
    PB_OUTPUT_TIMEOUT=30000, PB_BUFFER_TIMEOUT=125000, PB_REFILL_GRACE=2000
};

struct playback_session {
    char line[1024];
    size_t used;
    bool discard, blocked, tracking, buffer_timeout;
    unsigned invalid, pending, values[3];
    uint64_t blocked_at, started, progress, refill_until;
    unsigned elapsed, received;
    enum playback_phase tracked;
};
static inline void playback_reset(struct playback_session *s){
    memset(s,0,sizeof(*s));
}

/* Commands set absolute values. Retain just the latest of each until a
 * single atomic pipe write succeeds. Stop always uses process cancellation. */
static inline bool playback_queue(struct playback_session *s,enum playback_command op,unsigned value){
    static const unsigned bounds[]={86400000,120,1};
    if((unsigned)op>=3||value>bounds[op])return false;
    s->pending|=1u<<op;
    s->values[op]=value;
    return true;
}
static inline enum playback_delivery playback_flush(struct playback_session *s,
                                                     int (*send_bytes)(const char*,size_t),uint64_t t){
    if(!s->pending)return PB_SENT;
    static const char *const names[]={"seek","volume","pause"};
    char line[96]; /* less than POSIX PIPE_BUF even on the smallest pipes */
    size_t used=0;
    for(unsigned i=0;i<3;i++){
        if(!(s->pending&(1u<<i)))continue;
        int n=snprintf(line+used,sizeof(line)-used,"%s %u\n",names[i],s->values[i]);
        if(n<0||(size_t)n>=sizeof(line)-used)return PB_BROKEN;
        used+=(size_t)n;
    }
    int n=send_bytes(line,used);
    if(n<0&&errno==EINTR)n=send_bytes(line,used);
    if(n==(int)used){
        s->pending=0;s->blocked=false;
        return PB_SENT;
    }
    if(n>=0||(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR))return PB_BROKEN;
    if(!s->blocked){s->blocked_at=t;s->blocked=true;}
    return t-s->blocked_at>=PB_CONTROL_TIMEOUT?PB_BROKEN:PB_BLOCKED;
}

/* The child can split a record anywhere or publish several at once. A bad
 * record must be discarded through its newline, never parsed as a prefix. */
static inline void playback_feed(struct playback_session *s,const char *bytes,size_t len,
                                 void (*event)(const char*)){
    for(size_t i=0;i<len;i++){
        unsigned char b=(unsigned char)bytes[i];
        if(b=='\n'){
            if(s->discard)s->invalid++;
            else if(s->used){s->line[s->used]=0;event(s->line);}
            s->used=0;s->discard=false;
        }else if(!b||s->used>=sizeof(s->line)-1)s->discard=true;
        else if(!s->discard)s->line[s->used++]=(char)b;
    }
}

/* Count progress, not heartbeats. Route handoff and network recovery own
 * their deadlines. Pause may last indefinitely. A sparse seek can leave
 * the published file prefix unchanged, so allow the FLAC wait interval. */
static inline bool playback_stalled_for_source(struct playback_session *s,uint64_t t,enum playback_phase phase,
                                              unsigned elapsed,unsigned received,bool complete_file){
    if(phase!=PB_STARTING&&phase!=PB_PLAYING&&phase!=PB_BUFFERING){
        s->tracking=false;
        return false;
    }
    if(!s->tracking||(s->tracked==PB_STARTING)!=(phase==PB_STARTING)){
        s->tracking=true;s->started=t;s->progress=t;s->refill_until=0;
    }else if(elapsed!=s->elapsed||(phase!=PB_PLAYING&&received>s->received)){
        s->progress=t;s->refill_until=0;
    }else if(s->tracked==PB_BUFFERING&&phase==PB_PLAYING&&!s->refill_until&&
             t-s->progress>=PB_OUTPUT_TIMEOUT-PB_REFILL_GRACE){
        /* The decoder clears buffering before reopening PCM and filling
         * its ring. Permit one restart per real advance, not per toggle. */
        s->refill_until=t+PB_REFILL_GRACE;
    }
    s->elapsed=elapsed;s->received=received;s->tracked=phase;
    if(phase==PB_STARTING)
        return t-s->progress>=PB_START_TIMEOUT||
               (!complete_file&&t-s->started>=PB_START_LIMIT);
    return t-s->progress>=PB_BUFFER_TIMEOUT||
           (phase==PB_PLAYING&&t-s->progress>=PB_OUTPUT_TIMEOUT&&t>=s->refill_until);
}
static inline bool playback_stalled(struct playback_session *s,uint64_t t,enum playback_phase phase,
                                    unsigned elapsed,unsigned received){
    return playback_stalled_for_source(s,t,phase,elapsed,received,false);
}
#endif
