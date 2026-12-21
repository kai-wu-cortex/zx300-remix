/* SPDX-License-Identifier: MIT
 * The control thread owns this slot and the reader. A catalog worker must
 * supply independent, nonblocking snapshots. No paths or indices from HTTP.
 */
#ifndef ZX_SONY_CATALOG_HANDOFF_H
#define ZX_SONY_CATALOG_HANDOFF_H
#include "sony_stream_parent.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
enum { SC_TICKET_MS=5000 };
struct sc_observation {
    struct sp_source source;
    struct sp_selection view;
    uint32_t revision;
    uint64_t observed_ms;
};
struct sc_slot {
    struct sp_parent *reader;
    void *owner;
    bool (*read)(void *,struct sc_observation *);
    uint32_t ticket,revision,entry,duration,output;
    uint64_t generation,file,issued;
    char id[19],dir[16],name[11];
    bool consumed,revoked;
    uint32_t bound_revision,bound_entry;
};
static inline bool sc_match(struct sc_slot *c,uint64_t now,struct sc_observation *o){
    struct sp_parent *p=c->reader;
    if(!p->active||!p->armed||p->stop_pending||p->draining||p->failed||p->eof||p->ready||
       now<c->issued||now-c->issued>=SC_TICKET_MS||!c->read(c->owner,o))return false;
    const struct zx_sony_approval *g=&o->source.grant;
    char expected[48];
    int n=snprintf(expected,sizeof(expected),"/contents/MUSIC/%s/%s",c->dir,c->name);
    return n>0&&(size_t)n<sizeof(expected)&&o->observed_ms>=c->issued&&o->observed_ms<=now&&
           now-o->observed_ms<=350&&o->revision==c->revision&&g->entry==c->entry&&
           o->source.song_id&&!strcmp(o->source.song_id,c->id)&&g->ticket==c->ticket&&
           g->file==c->file&&g->generation==c->generation&&g->issued_ms==c->issued&&
           g->track==1&&g->tracks==1&&g->duration_ms==c->duration&&g->output==c->output&&
           o->view.wired==g->output&&o->view.matches==1&&o->view.storage_local&&o->view.released&&
           !strncmp(o->view.readback.uri,expected,sizeof(expected))&&
           ((g->codec==ZX_SONY_FLAC&&o->view.readback.format==9&&!strcmp(c->name,"track.flac"))||
            (g->codec==ZX_SONY_MP3&&o->view.readback.format==2&&!strcmp(c->name,"track.mp3")));
}
static inline bool sc_current(struct sc_slot *c,uint64_t now,struct sc_observation *o){
    if(!c||!c->reader||c->consumed||c->revoked||!c->read||!c->owner)return false;
    if(sc_match(c,now,o))return true;
    /* A transient loss of the jack or PCM barrier is terminal even if
     * the following status poll sees the initial state again. */
    c->revoked=true;
    return false;
}
/* Call once at ZX_SONY_ARMED after the reader has released scanner handles.
 * Do not reuse the slot until its owner has drained and reaped the reader. */
static inline bool sc_offer(struct sc_slot *c,struct sp_parent *reader,void *owner,
                            bool (*readback)(void *,struct sc_observation *),uint64_t now){
    struct sc_observation o={0};
    if(!c||c->reader||c->revoked||!reader||reader->stop_pending||reader->draining||reader->failed||
       !owner||!readback||!readback(owner,&o))return false;
    const struct zx_sony_approval *g=&o.source.grant;
    const char *id=o.source.song_id,*uri=o.view.readback.uri;
    static const char prefix[]="/contents/MUSIC/ZXStream-";
    if(!c->bound_revision||c->bound_revision!=o.revision||c->bound_entry!=g->entry||
       !id||!*id||*id=='0'||strlen(id)>18||strspn(id,"0123456789")!=strlen(id)||
       !g->ticket||g->ticket>UINT32_MAX||!g->generation||!g->file||!g->entry||
       g->entry==UINT32_MAX||!o.revision||!g->duration_ms||
       (g->output!=35&&g->output!=44)||strncmp(uri,prefix,sizeof(prefix)-1)||
       !memchr(uri,0,sizeof(o.view.readback.uri))||
       strspn(uri+sizeof(prefix)-1,"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")!=6)return false;
    struct sc_slot next={.reader=reader,.owner=owner,.read=readback,
        .ticket=(uint32_t)g->ticket,.revision=o.revision,.entry=g->entry,.duration=g->duration_ms,
        .output=g->output,.generation=g->generation,.file=g->file,.issued=g->issued_ms,
        .bound_revision=c->bound_revision,.bound_entry=c->bound_entry};
    strcpy(next.id,id);
    memcpy(next.dir,uri+sizeof("/contents/MUSIC/")-1,15);
    strcpy(next.name,g->codec==ZX_SONY_FLAC?"track.flac":"track.mp3");
    struct sc_observation fresh={0};
    if(!sc_current(&next,now,&fresh))return false;
    *c=next;
    return true;
}
#ifdef __linux__
/* The worker reports an independently resolved, stable single row after
 * CANDIDATE. Keep its revision pinned across the asynchronous FUSE barrier.
 * A failed transition never falls through to the other decoder. */
static inline bool sc_transition(struct sc_slot *c,struct sp_parent *p,int event,void *owner,
                                 bool (*readback)(void *,struct sc_observation *),uint64_t now){
    if(!p||!p->active||p->stop_pending||p->draining||p->failed||p->ready)return false;
    if(c&&!c->reader&&!c->revoked&&owner&&readback){
        if(event==ZX_SONY_CANDIDATE&&!c->bound_revision){
            struct sc_observation current={0};
            if(readback(owner,&current)){
                const struct zx_sony_approval *g=&current.source.grant;
                if(current.revision&&g->entry&&g->entry!=UINT32_MAX&&g->track==1&&g->tracks==1&&
                   current.observed_ms>=g->issued_ms&&current.observed_ms<=now&&
                   now-current.observed_ms<=350&&sp_bind(p,&current.source,&current.view,now)){
                    c->bound_revision=current.revision;c->bound_entry=g->entry;
                    c->owner=owner;c->read=readback;
                    return true;
                }
            }
        }else if(event==ZX_SONY_ARMED&&c->owner==owner&&c->read==readback&&
                 sc_offer(c,p,owner,readback,now))return true;
    }
    if(c)c->revoked=true;
    if(!p->draining&&!p->failed)sp_stop(p,now);
    return false;
}
#endif
static inline bool sc_status(struct sc_slot *c,uint64_t now,cJSON *j){
    struct sc_observation o={0};
    if(!sc_current(c,now,&o))return false;
    cJSON *v=cJSON_CreateObject();
    if(v&&cJSON_AddStringToObject(v,"id",c->id)&&cJSON_AddStringToObject(v,"folder",c->dir)&&
       cJSON_AddStringToObject(v,"name",c->name)&&cJSON_AddNumberToObject(v,"entry",c->entry)&&
       cJSON_AddNumberToObject(v,"ticket",c->ticket)&&cJSON_AddNumberToObject(v,"revision",c->revision)&&
       cJSON_AddNumberToObject(v,"durationMs",c->duration)&&cJSON_AddBoolToObject(v,"released",true)&&
       cJSON_AddBoolToObject(v,"ready",true)&&cJSON_AddItemToObject(j,"sonyCatalog",v))return true;
    cJSON_Delete(v);return false;
}
static inline char *sc_grant(struct sc_slot *c,uint64_t now,const char *ticket,const char *body,size_t len){
    struct sc_observation o={0};
    if(!ticket||!body||!len||len>96||memchr(body,0,len)||!sc_current(c,now,&o))return NULL;
    char expected[16];snprintf(expected,sizeof(expected),"%u",c->ticket);
    if(strcmp(expected,ticket))return NULL;
    const char *end=NULL;
    cJSON *j=cJSON_ParseWithLengthOpts(body,len,&end,0);
    cJSON *entry=cJSON_GetObjectItemCaseSensitive(j,"entry"),*rev=cJSON_GetObjectItemCaseSensitive(j,"revision");
    bool ok=cJSON_IsObject(j)&&end==body+len&&cJSON_GetArraySize(j)==2&&
        cJSON_IsNumber(entry)&&entry->valuedouble==c->entry&&cJSON_IsNumber(rev)&&rev->valuedouble==c->revision;
    cJSON_Delete(j);
    if(!ok)return NULL;
    char *reply=malloc(128);
    if(!reply)return NULL;
    /* The last HTTP round trip cannot extend the original authorization.
     * Count from the host's pre-check, before sp_take reopens the feed. */
    unsigned remaining=SC_TICKET_MS-(unsigned)(now-c->issued);
    snprintf(reply,128,"{\"armed\":true,\"entry\":%u,\"revision\":%u,\"ticket\":%u,\"remainingMs\":%u}",
             c->entry,c->revision,c->ticket,remaining);
    c->consumed=true;
    if(!sp_take(c->reader,&o.source,&o.view,now)){free(reply);return NULL;}
    return reply;
}
#endif
