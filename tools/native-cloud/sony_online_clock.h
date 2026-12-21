/* SPDX-License-Identifier: MIT. The UI reports the already selected Sony page,
 * never the PCM owner, file identity, requester or decoder. One outstanding
 * challenge per selection. A delayed reply cannot renew a stale clock. */
#ifndef ZX_SONY_ONLINE_CLOCK_H
#define ZX_SONY_ONLINE_CLOCK_H
#include "sony_catalog_handoff.h"
struct sc_play_clock {
    uint64_t sent,received,proven,end_at,shared_at;
    uint32_t challenge,position,route,rate,bits,streak,wired_jack,repeat_ms;
    bool moving,matched,advanced,witnessed,checked;
};
static inline bool sc_live_slot(const struct sc_slot *s){
    return s&&s->consumed&&!s->revoked&&s->reader&&s->reader->ready&&s->reader->active&&
        !s->reader->failed&&!s->reader->draining&&!s->reader->eof&&s->ticket&&s->entry&&s->duration;
}
static inline void sc_clock_reset(struct sc_play_clock *c){
    uint32_t previous=c->challenge;
    bool advanced=c->advanced;
    memset(c,0,sizeof(*c));c->challenge=previous;c->advanced=advanced;
}
/* Consuming a grant doesn't mean the UI delivered its click. Bound that
 * wait, without treating a later pause as a failed handoff. The caller
 * must independently check that neither player owns the audio device. */
static inline bool sc_clock_start_expired(const struct sc_play_clock *c,uint64_t granted,uint64_t now){
    return granted&&now>=granted&&now-granted>=15000&&!c->advanced;
}
static inline bool sc_clock_fresh(const struct sc_play_clock *c,uint64_t now){
    return c->received&&now>=c->received&&now-c->received<=750;
}
static inline bool sc_clock_verified(const struct sc_play_clock *c,uint64_t now){
    return c->moving&&sc_clock_fresh(c,now)&&c->proven&&now>=c->proven&&now-c->proven<=700;
}
static inline bool sc_clock_at_end(const struct sc_play_clock *c,const struct sc_slot *s,uint64_t now){
    return c->witnessed&&c->matched&&!c->moving&&sc_clock_fresh(c,now)&&
           c->end_at&&now>=c->end_at&&now-c->end_at<=2000&&c->position==s->duration;
}
/* The local decoder's elapsed counter stops when Sony owns playback. A
 * previous, independently witnessed selection may guide prefetch after
 * the download finishes, but is never proof of current PCM ownership. */
static inline bool sc_clock_prefetch(const struct sc_play_clock *c,const struct sc_slot *s,
                                      uint64_t now,unsigned *position){
    if(!position||!sc_live_slot(s)||!c->witnessed||!c->matched||!c->moving||
       !sc_clock_fresh(c,now)||c->position>=s->duration)return false;
    *position=c->position;
    return true;
}
static inline void sc_clock_status(struct sc_play_clock *c,const struct sc_slot *s,uint64_t now,cJSON *j,
                                   uint32_t jack){
    if(!sc_live_slot(s))return;
    /* The ordinary 2.02 cover page exposes no output enum. Only attest
     * the connector after the live jack and selection were read back. */
    if((jack!=35&&jack!=44)||jack!=s->output){
        sc_clock_reset(c);return;
    }
    c->wired_jack=jack;
    if(!c->sent||now<c->sent||now-c->sent>600){
        if(!++c->challenge)++c->challenge;
        c->sent=now;
    }
    cJSON *packet=cJSON_AddObjectToObject(j,"sonyTransport");
    if(!packet)return;
    cJSON_AddNumberToObject(packet,"ticket",s->ticket);
    cJSON_AddNumberToObject(packet,"challenge",c->challenge);
    cJSON_AddNumberToObject(packet,"wiredJack",c->wired_jack);
    cJSON_AddStringToObject(packet,"id",s->id);
    cJSON_AddNumberToObject(packet,"entry",s->entry);
    cJSON_AddNumberToObject(packet,"revision",s->revision);
    cJSON_AddStringToObject(packet,"folder",s->dir);
    cJSON_AddStringToObject(packet,"name",s->name);
    cJSON_AddNumberToObject(packet,"durationMs",s->duration);
    bool matched=c->matched&&sc_clock_fresh(c,now);
    cJSON_AddBoolToObject(packet,"matched",matched);
    cJSON_AddBoolToObject(packet,"moving",matched&&c->moving);
    if(s->reader->finalized)cJSON_AddBoolToObject(packet,"completeFile",true);
    if(sc_clock_at_end(c,s,now))cJSON_AddBoolToObject(packet,"atEnd",true);
    if(matched)cJSON_AddNumberToObject(packet,"position",c->position);
    bool confirmed=sc_clock_verified(c,now);
    bool shared=matched&&c->moving&&c->shared_at&&now>=c->shared_at&&now-c->shared_at<=700;
    if(confirmed||shared){
        cJSON_AddBoolToObject(packet,confirmed?"confirmed":"sharedPcm",true);
        cJSON_AddNumberToObject(packet,"rate",c->rate);
        cJSON_AddNumberToObject(packet,"bits",c->bits);
    }
}
static inline bool sc_u32(const cJSON *j,const char *key,uint32_t *out){
    const cJSON *n=cJSON_GetObjectItemCaseSensitive(j,key);
    if(!cJSON_IsNumber(n)||!(n->valuedouble>=0&&n->valuedouble<=UINT32_MAX))return false;
    *out=(uint32_t)n->valuedouble;
    return n->valuedouble==*out;
}
static inline bool sc_clock_reply(struct sc_play_clock *c,const struct sc_slot *s,uint64_t now,
                                   const char *body,size_t size){
    if(!sc_live_slot(s)||!c->sent||now<c->sent||now-c->sent>600||
       !body||!size||size>192||memchr(body,0,size))return false;
    const char *end=NULL;
    cJSON *j=cJSON_ParseWithLengthOpts(body,size,&end,0);
    uint32_t challenge,ticket,entry,position,duration,track,tracks,route;
    bool valid=cJSON_IsObject(j)&&end==body+size&&cJSON_GetArraySize(j)==8&&
        sc_u32(j,"challenge",&challenge)&&challenge==c->challenge&&
        sc_u32(j,"ticket",&ticket)&&ticket==s->ticket&&sc_u32(j,"entry",&entry)&&
        sc_u32(j,"position",&position)&&sc_u32(j,"duration",&duration)&&
        sc_u32(j,"track",&track)&&sc_u32(j,"tracks",&tracks)&&sc_u32(j,"route",&route);
    cJSON_Delete(j);
    if(!valid)return false;
    if(entry!=s->entry||track!=1||tracks!=1||duration!=s->duration||position>duration||
       c->wired_jack!=s->output||(route>2&&route!=c->wired_jack)||(c->matched&&c->route!=route)){
        sc_clock_reset(c);return false;
    }
    uint64_t dt=now-c->received;
    if(now<c->received||dt>2000)c->witnessed=false;
    c->checked=false;
    bool repeat=c->matched&&c->moving&&c->position==position&&position%1000==0&&
                dt>=250&&dt<=700;
    if(!c->witnessed||!c->matched)c->streak=0;
    else if(!repeat){
        c->streak=c->repeat_ms?
            zx_sony_tail_after_repeat(c->streak,c->position,position,duration,c->repeat_ms,dt):
            zx_sony_tail_step(c->streak,c->position,position,duration,dt);
    }
    c->repeat_ms=repeat?(uint32_t)dt:0;
    if(position!=duration||!sc_clock_fresh(c,now))c->end_at=0;
    else if(c->streak==3)c->end_at=now;
    c->moving=position<duration&&sc_clock_fresh(c,now)&&dt>0&&position>c->position&&position-c->position<=dt+1000;
    if(c->moving)c->advanced=true;
    if(!c->moving)c->proven=c->shared_at=0;
    c->position=position;c->received=now;c->sent=0;c->matched=true;c->route=route;
    return true;
}
static inline bool sc_clock_observe(const struct sc_play_clock *c,const struct sc_slot *s,
                                     uint64_t now,struct zx_sony_transport *out){
    if(!sc_live_slot(s)||!c->matched||(!c->moving&&!c->repeat_ms)||!sc_clock_fresh(c,now))return false;
    *out=(struct zx_sony_transport){s->ticket,s->generation,s->file,0,
        s->entry,1,1,s->duration,s->output,c->moving?1u:2u,c->position,ZX_SONY_UNKNOWN,0,0};
    return true;
}
static inline void sc_clock_event(struct sc_play_clock *c,const struct sc_slot *s,uint64_t now,
                                    int result,const struct zx_sony_event *e){
    if(result==SP_WAIT)return;
    c->proven=c->shared_at=0;
    if(!sc_live_slot(s))return;
    bool shared=result==(s->reader->finalized?ZX_SONY_SHARED_FILE_PCM:ZX_SONY_SHARED_PCM);
    if((!shared&&result!=(s->reader->finalized?ZX_SONY_FILE_EVIDENCE:ZX_SONY_EVIDENCE))||
       !sc_clock_fresh(c,now)||!c->moving||
       !e||!e->handle||e->ticket!=s->ticket||e->generation!=s->generation||e->entry!=s->entry||
       e->position_ms!=c->position||!e->rate||!e->bits||now<e->at_ms||now-e->at_ms>200)return;
    c->rate=e->rate;c->bits=e->bits;
    if(shared){
        c->shared_at=e->at_ms;c->witnessed=false;c->end_at=0;c->streak=0;
        return;
    }
    c->proven=e->at_ms;c->witnessed=true;
}
/* This is a one-use preflight for a local UI gesture. It cannot itself
 * send a command to Sony. Pausing stops new PCM evidence, so retain prior
 * attribution only on the same live, continuously observed selection. */
enum sc_operation { SC_PAUSE=1,SC_PLAY,SC_SEEK,SC_NEXT,SC_PREVIOUS,SC_END };
static inline unsigned sc_clock_request(struct sc_play_clock *c,const struct sc_slot *s,uint64_t now,
                                        const char *body,size_t size,bool idle,bool transfer){
    if(!sc_live_slot(s)||!c->matched||!c->witnessed||c->checked||c->sent||
       !sc_clock_fresh(c,now)||!body||!size||size>192||memchr(body,0,size))return false;
    const char *end=NULL;
    cJSON *j=cJSON_ParseWithLengthOpts(body,size,&end,0);
    uint32_t ticket,challenge,entry,revision,route,operation;
    bool valid=cJSON_IsObject(j)&&end==body+size&&cJSON_GetArraySize(j)==6&&
        sc_u32(j,"ticket",&ticket)&&ticket==s->ticket&&
        sc_u32(j,"challenge",&challenge)&&challenge==c->challenge&&
        sc_u32(j,"entry",&entry)&&entry==s->entry&&
        sc_u32(j,"revision",&revision)&&revision==s->revision&&
        sc_u32(j,"route",&route)&&route==c->route&&
        sc_u32(j,"operation",&operation)&&operation>=(transfer?SC_NEXT:SC_PAUSE)&&
        operation<=(transfer?SC_END:SC_SEEK);
    cJSON_Delete(j);
    if(!valid)return false;
    c->checked=true;
    if(operation==SC_END&&!sc_clock_at_end(c,s,now))return 0;
    if((transfer||operation==SC_PLAY)&&(!idle||c->moving))return 0;
    c->end_at=0;c->streak=0;
    return operation;
}
static inline bool sc_clock_control(struct sc_play_clock *c,const struct sc_slot *s,uint64_t now,
                                     const char *body,size_t size,bool idle){
    return sc_clock_request(c,s,now,body,size,idle,false)!=0;
}
#endif
