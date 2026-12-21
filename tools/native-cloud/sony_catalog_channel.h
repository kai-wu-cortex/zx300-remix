/* SPDX-License-Identifier: MIT. Private SOCK_SEQPACKET between launcher and
 * the single-use Sony indexer. Neither a public path API nor a playback API. */
#ifndef ZX_SONY_CATALOG_CHANNEL_H
#define ZX_SONY_CATALOG_CHANNEL_H
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
struct sc_request {
    uint64_t ticket,issued;
    uint32_t bytes,codec;
    char folder[16];
};
struct sc_report {
    uint64_t ticket,at;
    uint32_t entry,revision;
};
static inline uint64_t sc_clock(void){
    struct timespec ts;
    if(clock_gettime(CLOCK_MONOTONIC,&ts))return 0;
    return (uint64_t)ts.tv_sec*1000+ts.tv_nsec/1000000;
}
static inline bool sc_request_ok(const struct sc_request *q,uint64_t now){
    return q&&q->ticket&&q->ticket<=UINT32_MAX&&q->issued&&now>=q->issued&&now-q->issued<5000&&
        q->bytes>16384&&q->bytes<=536870912&&(q->codec==1||q->codec==2)&&
        !memcmp(q->folder,"ZXStream-",9)&&!q->folder[15]&&
        strspn(q->folder+9,"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")==6;
}
static inline bool sc_report_ok(const struct sc_request *q,const struct sc_report *prior,
                                const struct sc_report *row,uint64_t now){
    return sc_request_ok(q,now)&&row->ticket==q->ticket&&row->at>=q->issued&&row->at<=now&&
        now-row->at<=350&&row->entry&&row->entry!=UINT32_MAX&&row->revision&&
        (!prior->ticket||(prior->ticket==row->ticket&&prior->entry==row->entry&&
        prior->revision==row->revision&&prior->at<row->at));
}
#endif
