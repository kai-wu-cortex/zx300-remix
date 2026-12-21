// SPDX-License-Identifier: MIT. The Rust worker is real. No Sony object or audio device.
#include "sony_track_sequence.hpp"
#undef NDEBUG
#include <assert.h>
using namespace sony_stream;

struct TestPipe {
    static bool bind(sp_parent &p,const sp_source &s,const sp_selection &v,uint64_t t){
        return zx_sony_worker_bind(&p.worker,t,&s.grant,&v.readback)=='A';
    }
    static bool take(sp_parent &p,const sp_source &s,const sp_selection &v,uint64_t t){
        return zx_sony_worker_take(&p.worker,t,&s.grant,&v.readback)==1;
    }
    static void stop(sp_parent &p,uint64_t){assert(zx_sony_worker_drain(&p.worker)=='D');p.draining=true;}
};
struct Fake {
    struct Model {uint32_t id;} model={6};
    enum PlayState {Play=37}; // intentionally arbitrary, supplied by host
    bool currentSong=true,owner=true,idle=false,created=false;
    uint64_t time=1010;
    int opens=0,closes=0,reads=0;
    Snapshot row={{{"/tmp/zx-sony-stream-R83dF9/track.flac",9},1,44,true,true},8,6,1,1,65000};
    bool onOwnerThread(){return owner;}
    bool current(const sp_source &s){return currentSong&&s.grant.ticket==42;}
    uint64_t now(){return time;}
    Model *create(const char *text,size_t n){
        assert(!created&&n==strlen(text));
        assert(!strcmp(text,"{\"uri\":\"/tmp/zx-sony-stream-R83dF9/track.flac\",\"format\":9}"));
        created=true;
        return &model;
    }
    bool snapshot(Model *m,Snapshot &v){assert(m==&model);reads++;v=row;return true;}
    Fake *player(){return this;}
    PlayState initialPlayState(){return Play;}
    void reqOpen(Model *m,PlayState state,int offset){
        assert(m==&model&&state==Play&&offset==0&&reads==2);opens++;
    }
    void cancelOwned(Model *m){assert(m==&model);closes++;}
    bool releaseIfIdle(Model *m){assert(m==&model);return idle;}
};
#ifdef __linux__
// Compile the real parent/reader adapter too, not just the portable test pipe.
template class sony_stream::Submission<Fake,sony_stream::Pipes>;
template int sony_stream::poll<Fake>(Submission<Fake,Pipes>&,sp_parent&,const sp_source&,
                                     uint64_t,const zx_sony_transport*,zx_sony_event&);
#endif
static int line(sp_parent &p,const char *msg,uint64_t t){
    zx_sony_event e={};
    return zx_sony_worker_line(&p.worker,t,msg,strlen(msg),nullptr,&e);
}
static void run(int fault){
    sp_source s={"123","unused","unused",456,{42,900,5,82,0,0,0,0,44,2,262149,8192}};
    sp_parent p={};p.active=p.staged=true;
    assert(zx_sony_worker_stage(&p.worker,&s.grant,1000));
    Fake h;
    Submission<Fake,TestPipe> q(h,p);
    int event=line(p,"ready /tmp/zx-sony-stream-R83dF9/track.flac 262149\n",1010);
    assert(event==ZX_SONY_CANDIDATE);
    h.owner=false;assert(!q.dispatch(event,s)&&!h.created);h.owner=true;
    assert(q.dispatch(event,s)&&!h.opens&&!q.submitted());
    assert(q.maintain(s));
    assert(line(p,"armed\n",1050)==ZX_SONY_ARMED);
    p.armed=true;h.time=1060;
    switch(fault){
    case 1:h.row.revision++;break;
    case 2:h.row.entry++;break;
    case 3:h.row.selection.released=false;break;
    case 4:h.row.selection.wired=35;break;
    case 5:h.row.selection.readback.uri[20]='X';break;
    case 6:h.row.selection.matches=2;break;
    case 7:h.row.selection.storage_local=false;break;
    case 8:h.currentSong=false;break;
    case 9:h.time=5900;break;
    case 10:h.row.selection.readback.format=2;break;
    case 11:s.grant.generation++;break;
    case 12:h.row.tracks=2;break;
    }
    const bool opened=!fault||fault>12;
    assert(q.dispatch(ZX_SONY_ARMED,s)==opened);
    assert(!q.dispatch(ZX_SONY_ARMED,s)&&q.submitted()==opened&&h.opens==opened);
    if(opened){
        assert(q.maintain(s)&&!h.closes);
        if(fault==13)h.currentSong=false;
        if(fault==14)s.grant.output=35;
        if(fault==15)s.grant.generation++;
        if(fault==16)s.grant.file++;
        if(fault)assert(!q.maintain(s)&&!q.maintain(s)&&h.closes==1&&p.draining);
    }
    assert(q.stop()&&q.stop()&&h.closes==opened&&p.draining&&!q.release(SP_CLEAN));
    assert(line(p,"draining 0 0\n",6000)==ZX_SONY_DRAINING);
    assert(line(p,"drained\n",6001)==ZX_SONY_AWAIT_EXIT);
    assert(zx_sony_worker_finish(&p.worker,0));p.active=false;
    assert(!q.release(SP_CLEAN));h.idle=true;
    assert(!q.release(SP_FAILED)&&q.release(SP_CLEAN)&&!q.release(SP_CLEAN));
}
int main(){
    for(int n=0;n<=16;n++)run(n);
    puts("TRACK_SEQUENCE_OK single dispatch, 12 pre-open and 4 post-open cancellations, drain and release");
}
