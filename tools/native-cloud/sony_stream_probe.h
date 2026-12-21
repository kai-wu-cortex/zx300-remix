/* SPDX-License-Identifier: MIT. Borrow one pinned snapshot for Rust's codec probe. */
#ifndef ZX_SONY_STREAM_PROBE_H
#define ZX_SONY_STREAM_PROBE_H
#include "sony_feed.h"
#include "rust-lite/sony_worker.h"

extern uint32_t zx_sony_stream_audio_start(uint32_t,uint32_t,uint32_t,const void *,
                                          int (*)(const void *,uint32_t,uint8_t *,size_t));
extern uint32_t zx_sony_stream_header_need(uint32_t,uint32_t,uint32_t,const void *,
                                          int (*)(const void *,uint32_t,uint8_t *,size_t));
static inline int sp_read_published(const void *feed,uint32_t at,uint8_t *buf,size_t len){
    return len<=1536 && sony_feed_header(feed,at,buf,(unsigned)len);
}
/* Before acquiring the single-use catalog ticket, check the published
 * prefix. A sparse tail or preallocated MP3 is not a playable prefix. */
static inline uint32_t sp_header_need(const char *path,uint32_t total){
    struct sony_feed feed;
    if(!sony_feed_open(&feed,path,total))return UINT32_MAX;
    uint32_t need=UINT32_MAX;
    unsigned char magic[4];
    if(feed.verified||feed.prefix==total||
       (feed.mapped&&ranges_end(&feed.published,0)==total))need=total;
    else if(feed.mapped&&sony_feed_header(&feed,0,magic,sizeof(magic))){
        unsigned codec=!memcmp(magic,"fLaC",4)?ZX_SONY_FLAC:ZX_SONY_MP3;
        need=zx_sony_stream_header_need(codec,total,feed.prefix,&feed,sp_read_published);
    }
    sony_feed_close(&feed);
    return need;
}
extern uint32_t zx_sony_flac_duration(const uint8_t [42],uint32_t,uint32_t);
/* Call after sp_audio_start on the same snapshot. Never infer MP3 length
 * from byte count, especially for variable bitrate or a preallocated file. */
static inline uint32_t sp_track_duration(const struct sony_feed *feed,uint32_t codec,uint32_t listed){
    if(!feed||feed->failed||feed->fd<0||listed>86400000)return 0;
    if(codec==ZX_SONY_MP3)return listed;
    uint8_t header[42];
    if(codec!=ZX_SONY_FLAC||!sony_feed_header(feed,0,header,sizeof(header)))return 0;
    return zx_sony_flac_duration(header,feed->total,listed);
}
static inline uint32_t sp_audio_start(const struct sony_feed *feed,uint32_t codec){
#if defined(__linux__) && defined(ZX_SONY_CATALOG_LAB)
    /* Header probing never needs the very last byte. Preserve the live
     * parser's strict read ceiling even when the entire file is pinned. */
    if(feed&&feed->fixed&&feed->verified&&!feed->failed&&feed->fd>=0&&feed->total>16384)
        return zx_sony_stream_audio_start(codec,feed->total,feed->total-1,feed,sp_read_published);
#endif
    if(!feed||feed->failed||feed->verified||!feed->mapped||feed->fd<0||
       ranges_end(&feed->published,0)>=feed->total)return UINT32_MAX;
    return zx_sony_stream_audio_start(codec,feed->total,feed->prefix,feed,sp_read_published);
}
static inline bool sp_same_audio(const struct sony_feed *feed,const struct zx_sony_approval *g){
    if(g->audio_start==UINT32_MAX||sp_audio_start(feed,g->codec)!=g->audio_start)return false;
#ifdef ZX_SONY_CATALOG_LAB
    /* Recheck the exact duration at both bind and take. A nearby duration
     * is only meaningful before the source identity has been committed. */
    if(!g->duration_ms||sp_track_duration(feed,g->codec,g->duration_ms)!=g->duration_ms)return false;
#endif
    return true;
}
#endif
