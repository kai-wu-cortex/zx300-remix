/* SPDX-License-Identifier: MIT
 * Offline downloader-to-reader round trip. Only curl and time are simulated.
 * Run with tests/test_sony_producer.py in a fresh temporary directory. */
#define _DEFAULT_SOURCE
#include <assert.h>
#include <stdarg.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>
#include <curl/curl.h>
#define SONY_FEED_ROOT "."
#ifndef ZX_SONY_CATALOG_LAB
#define ZX_SONY_CATALOG_LAB
#endif
#include "sony_stream_probe.h"

#ifdef _WIN32
/* The device's stdio writes LF and replaces the previous state atomically. */
#define fopen(path,mode) fopen((path),strcmp((mode),"w")?(mode):"wb")
#define rename(src,dst) (ranges_replace((src),(dst))?0:-1)
#endif
#include "publisher.inc"
#ifdef _WIN32
#undef fopen
#undef rename
#endif

#define ROOT "."
#define CLOUD_HOST_TEST 1
#define TAIL (8u*STREAM_BLOCK)
#define TOTAL (TAIL+83u)
static bool cancelled,last_download_retryable;
static const char *err;
static uint64_t tick;
static unsigned attempts,lead;
static bool large_cover;
static unsigned frame;
static unsigned long long lo,hi;
static unsigned char source[TOTAL];
static struct range_transfer *transfer;
static struct sony_feed feed;
extern int32_t zx_sony_window(const uint8_t *,size_t,uint32_t,uint32_t,uint64_t,uint32_t,uint32_t *);

static void fake_clock(struct timespec *t){
    t->tv_sec=(time_t)(tick/1000);
    t->tv_nsec=(long)(tick%1000)*1000000;
}
static CURLcode option(CURLoption key,...){
    va_list v;
    va_start(v,key);
    if(key==CURLOPT_WRITEDATA)transfer=va_arg(v,struct range_transfer *);
    if(key==CURLOPT_RANGE)assert(sscanf(va_arg(v,char *),"%llu-%llu",&lo,&hi)==2);
    va_end(v);
    return CURLE_OK;
}
static CURLcode perform(void);
#define clock_gettime(id,t) fake_clock(t)
#define usleep(us) (tick+=(us)/1000)
#undef curl_easy_setopt
#define curl_easy_setopt(c,k,v) ((void)(c),option((k),(v)))
#define curl_easy_perform(c) perform()
#define curl_easy_init() ((CURL*)&tick)
#define curl_easy_cleanup(c) ((void)(c))
#include "../pan/range_download.h"

static int32_t plan(uint32_t pos,uint32_t count,uint32_t *missing){
    unsigned char map[1032];
    uint32_t prefix;
    size_t n;
    assert(sony_feed_snapshot(&feed,&prefix,map,&n));
    assert(n==sizeof(map));
    return zx_sony_window(map,n,TOTAL,prefix,pos,count,missing);
}
static void demand(uint32_t pos,uint32_t count,uint32_t gap){
    uint32_t missing=UINT32_MAX;
    assert(plan(pos,count,&missing)==-2 && missing==gap);
    assert(sony_feed_need(&feed,missing));
    assert(ranges_requested(stream_path,TOTAL)==gap/STREAM_BLOCK*STREAM_BLOCK);
}
static void expect_bytes(uint32_t pos,uint32_t count){
    unsigned char buf[2*STREAM_BLOCK];
    uint32_t missing,expected=TOTAL-pos<count?TOTAL-pos:count;
    assert(count<=sizeof(buf) && plan(pos,count,&missing)==(int32_t)expected);
    if(!expected)return;
#ifdef _WIN32
    assert(_lseeki64(feed.fd,pos,SEEK_SET)==pos);
    assert(_read(feed.fd,buf,expected)==(int)expected);
#else
    assert(pread(feed.fd,buf,expected,pos)==(ssize_t)expected);
#endif
    assert(!memcmp(buf,source+pos,expected));
}
static void receive_bytes(size_t n){
    assert(n<=transfer->end-transfer->pos);
    assert(range_receive(source+transfer->pos,1,n,transfer)==n);
}
static CURLcode perform(void){
    struct range_transfer *r=transfer;
    char status[]="HTTP/1.1 206 Partial Content\r\n",range[96];
    assert(r && r->start==lo && r->end==hi+1 && hi<TOTAL);
    snprintf(range,sizeof(range),"Content-Range: bytes %llu-%llu/%u\r\n",lo,hi,TOTAL);
    assert(range_header(status,1,strlen(status),r)==strlen(status));
    assert(range_header(range,1,strlen(range),r)==strlen(range));
    assert(r->valid);
    switch(++attempts){
    case 1:
        assert(lo==0 && hi==TOTAL-1);
        receive_bytes(lead-1);
        assert(!stream_announced);
        receive_bytes(14); /* partial next block must remain hidden */
        /* The publisher already defers ID3, but announces FLAC even if
         * its first range is entirely STREAMINFO and cover art. */
        assert(!!stream_announced==(!large_cover||stream_flac));
        assert(sony_feed_open(&feed,stream_path,TOTAL));
        assert(feed.prefix==lead && !feed.verified);
        uint32_t codec=stream_flac?ZX_SONY_FLAC:ZX_SONY_MP3;
        assert(sp_audio_start(&feed,codec)==(large_cover?UINT32_MAX:frame));
        assert(sp_header_need(stream_path,TOTAL)==(large_cover?frame+(stream_flac?6:4):0));
        assert(sp_audio_start(&feed,stream_flac?ZX_SONY_MP3:ZX_SONY_FLAC)==UINT32_MAX);
        struct sony_feed_job job={.total=TOTAL,.bound=true,.flac=stream_flac};
        struct sony_feed pinned;
        assert(sony_feed_identity(feed.fd,&job.dev,&job.ino));
        if(!large_cover){
            assert(sony_feed_open_job(&pinned,stream_path,&job));
            assert(sp_audio_start(&pinned,codec)==sp_audio_start(&feed,codec));
            assert(sp_track_duration(&pinned,codec,0)==(stream_flac?65000:0));
            assert(sp_track_duration(&pinned,codec,64900)==(stream_flac?65000:64900));
            assert(sp_track_duration(&pinned,codec,66500)==(stream_flac?0:66500));
            assert(!sp_track_duration(&pinned,codec,UINT32_MAX));
            struct zx_sony_approval grant={.codec=codec,.audio_start=frame,.duration_ms=65000};
            assert(sp_same_audio(&pinned,&grant));
            grant.duration_ms=0;
            assert(!sp_same_audio(&pinned,&grant));
            if(stream_flac){
                grant.duration_ms=65001;
                assert(!sp_same_audio(&pinned,&grant));
                pinned.prefix=41;
                assert(!sp_track_duration(&pinned,codec,65000));
            }
            sony_feed_close(&pinned);
        }
        job.ino++;
        assert(!sony_feed_open_job(&pinned,stream_path,&job));
        expect_bytes(0,lead);
        demand(lead-13,24,lead);
        /* A later seek supersedes the first mailbox entry. */
        demand(TOTAL-48,64,TOTAL-48);
        tick=49;
        assert(!range_progress(r,0,0,0,0));
        tick=50;
        assert(range_progress(r,0,0,0,0) && r->redirected);
        return CURLE_ABORTED_BY_CALLBACK;
    case 2:
        assert(lo==TAIL && hi==TOTAL-1);
        receive_bytes(82);
        demand(TOTAL-48,64,TOTAL-48);
        receive_bytes(1);
        expect_bytes(TOTAL-48,64);
        assert(feed.prefix==lead && !feed.verified);
        if(large_cover)assert(sp_header_need(stream_path,TOTAL)==frame+(stream_flac?6:4));
        demand(lead-13,24,lead);
        break;
    case 3:
        assert(lo==lead && hi==TAIL-1);
        receive_bytes(STREAM_BLOCK+19);
        expect_bytes(lead-13,24);
        if(large_cover&&!stream_flac){
            assert(!stream_announced);
            receive_bytes(STREAM_BLOCK);
            assert(stream_announced);
        }
        assert(!sp_header_need(stream_path,TOTAL));
        assert(sp_audio_start(&feed,stream_flac?ZX_SONY_FLAC:ZX_SONY_MP3)==frame);
        if(large_cover){
            struct sony_feed_job job={.total=TOTAL,.bound=true,.flac=stream_flac};
            struct sony_feed pinned;
            assert(sony_feed_identity(feed.fd,&job.dev,&job.ino));
            assert(sony_feed_open_job(&pinned,stream_path,&job));
            assert(sp_audio_start(&pinned,stream_flac?ZX_SONY_FLAC:ZX_SONY_MP3)==frame);
            sony_feed_close(&pinned);
        }
        while(r->pos<r->end){
            size_t n=(size_t)(r->end-r->pos);
            receive_bytes(n>16301?16301:n);
        }
        break;
    default:
        assert(0);
    }
    return CURLE_OK;
}

int main(int argc,char **argv){
    assert(argc==2);
    large_cover=!strncmp(argv[1],"big-",4);
    stream_flac=!strcmp(argv[1]+(large_cover?4:0),"flac");
    lead=stream_flac?STREAM_BLOCK:2*STREAM_BLOCK;
    frame=(large_cover?lead:0)+(stream_flac?8192u:1034u);
    for(unsigned i=0;i<TOTAL;i++)source[i]=(unsigned char)(i*37u+i/STREAM_BLOCK);
    if(stream_flac){
        memset(source,0,42);
        memcpy(source,"fLaC\0\0\0\x22\x10\0\x10\0",12);
        memcpy(source+18,"\x0b\xb8\x02\xf0\x00\x2f\x9b\x80",8);
        memcpy(source+42,"\x86\0\x1f\xd2",4);
        if(large_cover)source[43]=1;
        memcpy(source+frame,"\xff\xf8\x90\x18",4);
    }else{
        memcpy(source,"ID3\3\0\0\0\0\10\0",10); /* 1024-byte tag */
        if(large_cover)source[7]=8; /* synchsafe 128 KiB + 1024 */
        memcpy(source+frame,"\xff\xfb\x92\0",4);
        memcpy(source+frame+418,"\xff\xfb\x92\0",4);
    }
    strcpy(stream_path,"./stream-123-456.mp3");
    snprintf(stream_state,sizeof(stream_state),"%s.state",stream_path);
    stream_total=TOTAL;
    FILE *file=fopen(stream_path,"w+b");
    assert(file);
    char buffer[STREAM_BLOCK];
    assert(!setvbuf(file,buffer,_IOFBF,sizeof(buffer)));
    if(!stream_flac){
        assert(!fseek(file,TOTAL-1,SEEK_SET) && fputc(0,file)==0 && !fflush(file));
        rewind(file);
    }
    assert(publish_stream(0,0));
    assert(fetch_ranges("fixture",file,TOTAL) && attempts==3);
    assert(!fclose(file));
    uint32_t missing=0;
    assert(plan(TOTAL-48,64,&missing)==-2 && missing==TOTAL-1);
    assert(feed.prefix==TOTAL && !feed.verified);
    /* Simulate the final checksum verdict, using the actual state publisher. */
    if(!strcmp(argv[1],"reject")){
        unsigned char map[1032];
        uint32_t prefix;
        size_t n;
        assert(publish_stream(0,-1));
        assert(!sony_feed_snapshot(&feed,&prefix,map,&n) && feed.failed);
        assert(publish_stream(TOTAL,1) && !sony_feed_snapshot(&feed,&prefix,map,&n));
    }else{
        assert(publish_stream(TOTAL,1));
        for(unsigned p=0;p<TOTAL;p+=2*STREAM_BLOCK)expect_bytes(p,2*STREAM_BLOCK);
        expect_bytes(TOTAL,1);
        assert(feed.verified);
    }
    sony_feed_close(&feed);
    return 0;
}
