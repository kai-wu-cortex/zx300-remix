/* SPDX-License-Identifier: MIT. In-memory tests. No FUSE mount or audio. */
#define _GNU_SOURCE
#include "sony_stream_fs.h"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>

static struct ss_stream s;
static void expect(uint64_t now,enum ss_phase phase,unsigned handles,unsigned pending){
    unsigned h,p;
    assert(ss_phase(&s,now,&h,&p)==phase);
    assert(h==handles&&p==pending);
}
static void paused_reader(void){
    uint64_t fd=ss_acquire(&s,false,2);
    assert(fd&&ss_handle(&s,fd)&&s.opened[0]==2);
    expect(3000,SS_RUNNING,1,0);
    ss_begin_drain(&s,3000);
    expect(3000,SS_WAIT_RELEASE,1,0);
    assert(!ss_acquire(&s,false,3001)&&!ss_acquire(&s,true,3001));
    /* Silence and an empty read queue do not close a paused Sony handle. */
    expect(60000,SS_WAIT_RELEASE,1,0);
    assert(ss_handle(&s,fd));
    ss_release(&s,false,fd);
    expect(60001,SS_CAN_UNMOUNT,0,0);
    assert(!ss_handle(&s,fd)&&!s.opened[0]);
}
static void scanner_release(void){
    memset(&s,0,sizeof(s));
    uint64_t file=ss_acquire(&s,false,1),dir=ss_acquire(&s,true,2);
    assert(file&&dir&&!ss_arm_idle(&s));
    s.pending[SS_QUEUE-1]=(struct ss_read){.unique=41,.fh=file};
    s.arming=true;
    assert(!ss_acquire(&s,true,3)&&!ss_acquire(&s,false,3)&&ss_handle(&s,file));
    assert(!ss_arm_idle(&s));
    ss_release(&s,false,file);
    assert(!ss_arm_idle(&s));
    ss_release(&s,true,dir);
    assert(!ss_arm_idle(&s));
    s.pending[SS_QUEUE-1].unique=0;
    assert(ss_arm_idle(&s));
    ss_begin_drain(&s,4);
    assert(!ss_arm_idle(&s)&&!s.arming);
    expect(5,SS_CAN_UNMOUNT,0,0);
}
static void outstanding_requests(void){
    memset(&s,0,sizeof(s));
    uint64_t dir=ss_acquire(&s,true,10);
    uint64_t first=ss_acquire(&s,false,11),second=ss_acquire(&s,false,12);
    assert(dir&&first&&second&&first!=second);
    s.pending[SS_QUEUE-1]=(struct ss_read){.unique=32,.fh=first};
    ss_begin_drain(&s,13);
    expect(13,SS_WAIT_RELEASE,3,1);
    ss_release(&s,false,second);
    ss_release(&s,false,second);
    ss_release(&s,false,0);
    expect(14,SS_WAIT_RELEASE,2,1);
    ss_release(&s,false,first);
    expect(15,SS_WAIT_RELEASE,1,1);
    ss_release(&s,true,dir);
    expect(16,SS_WAIT_RELEASE,0,1);
    s.pending[SS_QUEUE-1].unique=0;
    expect(17,SS_CAN_UNMOUNT,0,0);
}
static void stale_handles(void){
    memset(&s,0,sizeof(s));
    for(unsigned i=0;i<SS_QUEUE;i++)assert(ss_acquire(&s,false,i+1));
    assert(!ss_acquire(&s,false,9));
    uint64_t old=s.handles[0];
    ss_release(&s,false,old); /* outstanding OPEN was cancelled */
    uint64_t live=ss_acquire(&s,false,10);
    assert(live&&live!=old&&s.opened[0]==10);
    ss_release(&s,false,old);
    assert(ss_handle(&s,live));
    ss_begin_drain(&s,11);
    expect(12,SS_WAIT_RELEASE,SS_QUEUE,0);
}
static void deadlines(void){
    memset(&s,0,sizeof(s));
    expect(0,SS_RUNNING,0,0);
    ss_begin_drain(&s,0);
    expect(0,SS_CAN_UNMOUNT,0,0);
    /* EBUSY does not authorize lazy unmount as a successful drain. */
    expect(SS_DRAIN_MS,SS_TIMED_OUT,0,0);
    memset(&s,0,sizeof(s));
    assert(ss_acquire(&s,false,500));
    ss_begin_drain(&s,1000);
    ss_begin_drain(&s,1000+SS_DRAIN_MS-1);
    expect(1000+SS_DRAIN_MS-1,SS_WAIT_RELEASE,1,0);
    expect(1000+SS_DRAIN_MS,SS_TIMED_OUT,1,0);
    expect(999,SS_TIMED_OUT,1,0);
}
int main(void){
    paused_reader();scanner_release();outstanding_requests();stale_handles();deadlines();
    puts("SS_DRAIN_OK");
    return 0;
}
