// SPDX-License-Identifier: MIT
// Development host only. No pointer, index, enum value or callback comes from
// the UI. The Sony owner must retain the actual model until release() succeeds.
#ifndef ZX_SONY_TRACK_SEQUENCE_HPP
#define ZX_SONY_TRACK_SEQUENCE_HPP
#include "sony_stream_parent.h"
#include <stdio.h>
#include <string.h>

namespace sony_stream {
struct Snapshot {
    sp_selection selection;
    uint64_t revision; // changes on node, ID, edit or selection notifications
    uint32_t entry, track, tracks, duration_ms;
};

#ifdef __linux__
struct Pipes {
    static bool bind(sp_parent &p,const sp_source &s,const sp_selection &v,uint64_t t){
        return sp_bind(&p,&s,&v,t);
    }
    static bool take(sp_parent &p,const sp_source &s,const sp_selection &v,uint64_t t){
        return sp_take(&p,&s,&v,t);
    }
    static void stop(sp_parent &p,uint64_t t){sp_stop(&p,t);}
};
#endif

// Host owns the Qt thread, selected song and physical release observations.
// create() must construct an isolated, unplayed model. snapshot() reads back
// the selected node independently. Returning the input JSON is not a readback.
// No nested event loops in callbacks. Never emit both reqOpen and OnReqOpen.
template<class Host,class Reader>
class Submission {
    typedef typename Host::Model Model;
    Host &host;
    sp_parent &pipe;
    Model *model=nullptr;
    uint64_t revision=0;
    zx_sony_approval bound={};
    bool busy=false, sent=false, stopping=false, detached=false;
    struct Call {
        bool &busy;
        explicit Call(bool &b):busy(b){busy=true;}
        ~Call(){busy=false;}
    };
    bool reject(){
        stopping=true;
        if(!pipe.draining && !pipe.failed) Reader::stop(pipe,host.now());
        return false;
    }
    bool current(const sp_source &s) const {
        return host.onOwnerThread() && pipe.active && pipe.staged && !pipe.draining &&
               !pipe.failed && !pipe.eof && host.current(s) && !s.grant.entry &&
               !s.grant.track && !s.grant.tracks && !s.grant.duration_ms;
    }
    bool read(sp_source &s,Snapshot &v){
        if(!host.snapshot(model,v)||!v.revision||!v.entry||!v.duration_ms||
           v.track!=1||v.tracks!=1||v.selection.matches!=1||
           v.selection.wired!=s.grant.output||!v.selection.released||!v.selection.storage_local||
           !current(s))return false;
        s.grant.entry=v.entry;s.grant.track=v.track;
        s.grant.tracks=v.tracks;s.grant.duration_ms=v.duration_ms;
        return true;
    }
public:
    Submission(Host &h,sp_parent &p):host(h),pipe(p){}
    Submission(const Submission&)=delete;
    Submission& operator=(const Submission&)=delete;
    bool submitted() const {return sent;}
    bool activeOnOwner(const sp_parent &p) const {
        return &p==&pipe&&!busy&&!detached&&host.onOwnerThread();
    }
    // Check every tick, even when no reader events arrive. The host must
    // invalidate current() on selection, route or storage loss, not pause.
    // The live reservation stays unbound. Never retain borrowed path strings.
    bool maintain(const sp_source &live){
        if(!activeOnOwner(pipe)||stopping)return false;
        {
            Call guard(busy);
            const auto &g=live.grant;
            if(current(live)&&(!revision||
               (bound.ticket==g.ticket&&bound.issued_ms==g.issued_ms&&
                bound.generation==g.generation&&bound.file==g.file&&
                bound.output==g.output&&bound.codec==g.codec&&
                bound.total==g.total&&bound.audio_start==g.audio_start)))return true;
        }
        stop();
        return false;
    }
    // Called exactly once per CANDIDATE / ARMED event with the current live
    // reservation. The source strings are borrowed only for this call.
    bool dispatch(int event,const sp_source &live){
        if(busy||sent||stopping||detached||!host.onOwnerThread())return false;
        Call guard(busy);
        if(!current(live))return reject();
        sp_source s=live;
        Snapshot v={};
        if(event==ZX_SONY_CANDIDATE&&!model){
            zx_sony_node node={};
            if(!zx_sony_worker_node(&pipe.worker,host.now(),&node))return reject();
            // Worker validates the whole generated path and the exact codec.
            // Never interpolate a title, download URL or a caller-supplied path.
            char json[96];
            int n=snprintf(json,sizeof(json),"{\"uri\":\"%s\",\"format\":%u}",node.uri,node.format);
            if(n<=0||size_t(n)>=sizeof(json))return reject();
            model=host.create(json,size_t(n));
            if(!model||!read(s,v)||!Reader::bind(pipe,s,v.selection,host.now()))return reject();
            revision=v.revision;
            bound=live.grant;
            return true;
        }
        if(event!=ZX_SONY_ARMED||!model||!revision||!pipe.armed)return reject();
        auto *player=host.player();
        if(!player||!read(s,v)||revision!=v.revision||player!=host.player())return reject();
        auto state=host.initialPlayState();
        if(!current(live)||!Reader::take(pipe,s,v.selection,host.now()))return reject();
        // Qt metadata identifies argument 3 as offset_time, NOT track index.
        // Void signal: latch before entry, never retry or infer PCM ownership.
        sent=true;
        player->reqOpen(model,state,0);
        return true;
    }
    // The host cancels only its own selection. A successful stop does not
    // permit destroying the model until Qt, PCM and the reader have detached.
    bool stop(){
        if(busy||detached||!host.onOwnerThread())return false;
        Call guard(busy);
        if(!stopping){
            stopping=true;
            if(sent)host.cancelOwned(model);
            if(pipe.active&&!pipe.failed&&!pipe.draining)Reader::stop(pipe,host.now());
        }
        return true;
    }
    bool release(int terminal){
        if(busy||detached||!stopping||!host.onOwnerThread()||pipe.active||
           terminal!=SP_CLEAN||pipe.failed)return false;
        Call guard(busy);
        if(model&&!host.releaseIfIdle(model))return false;
        model=nullptr;detached=true;
        return true;
    }
};
#ifdef __linux__
// Every event must continue to the caller, including after stop, until reaped.
// SP_FAILED requires independent teardown verification, never local fallback.
template<class Host>
int poll(Submission<Host,Pipes> &q,sp_parent &p,const sp_source &live,uint64_t now,
         const zx_sony_transport *transport,zx_sony_event &out){
    out=zx_sony_event{};
    if(!q.activeOnOwner(p))return SP_FAILED;
    int r=sp_step(&p,now,transport,&out);
    if(p.failed||p.draining||r==SP_CLEAN||r==SP_FAILED)q.stop();
    if(q.maintain(live)){
        if(r==ZX_SONY_CANDIDATE||r==ZX_SONY_ARMED)q.dispatch(r,live);
    }else if(r==ZX_SONY_EVIDENCE||r==ZX_SONY_FILE_EVIDENCE||r==ZX_SONY_SHARED_PCM||
              r==ZX_SONY_SHARED_FILE_PCM||r==ZX_SONY_SAMPLE||r==ZX_SONY_CANDIDATE||r==ZX_SONY_ARMED){
        out=zx_sony_event{};
        return SP_WAIT;
    }
    return r;
}
#endif
}
#endif
