/* SPDX-License-Identifier: MIT. Estimate the playable prefix, never file
 * length (a seek may have filled unrelated blocks at the end of the file). */
#ifndef ZX_STREAM_START_H
#define ZX_STREAM_START_H
#include <stdbool.h>
#include <stdint.h>
struct stream_start {
    uint64_t since,last;
    unsigned base,seen,rate,seconds;
    bool sampled,holding,early;
};

/* The worker publishes whole 64 KiB blocks. Measure between publications,
 * not between UI polls. Discount bursts and do not charge URL lookup time. */
static inline void stream_measure(struct stream_start *m,uint64_t now,unsigned bytes){
    if(!m->sampled||bytes<m->seen||now<m->last){
        *m=(struct stream_start){.sampled=true,.since=now,.last=now,.base=bytes,.seen=bytes};
        return;
    }
    if(bytes==m->seen){
        if(now-m->last>=15000)m->rate=0;
        return;
    }
    m->last=now;m->seen=bytes;
    uint64_t ms=now-m->since,delta=bytes-m->base;
    if(ms<(m->rate?6000u:2000u))return;
    unsigned rate=(unsigned)(delta*1000/ms);
    /* A hole closing after a seek is not a network speed measurement. */
    if(rate>375000)rate=375000;
    m->rate=m->rate?(m->rate+rate)/2:rate;
    m->since=now;m->base=bytes;
}

/* Keep 15% of measured capacity in reserve. Once enough has arrived to
 * cover the predicted deficit the decoder streams the rest as usual. */
static inline bool stream_hold(struct stream_start *m,unsigned bytes,unsigned total,int duration){
    m->seconds=0;
    if(m->early||duration<=0||duration>86400000||!total||bytes>=total)return false;
    uint64_t floor=(uint64_t)total*3000/(unsigned)duration;
    if(floor>total)floor=total;
    if(!m->rate)return true;
    uint64_t future=(uint64_t)m->rate*(unsigned)duration*85/100000;
    unsigned target=future>=total?0:total-(unsigned)future;
    if(target<floor)target=(unsigned)floor;
    if(bytes>=target)return false;
    m->seconds=(target-bytes+m->rate-1)/m->rate;
    return true;
}
#endif
