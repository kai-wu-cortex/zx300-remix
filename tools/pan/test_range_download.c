/* Tests production callbacks against deliberately wrong CDN responses. */
#define _DEFAULT_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>
#include <curl/curl.h>
#include "../native-cloud/stream_ranges.h"
#define ROOT "."
static volatile int cancelled;
static char stream_path[512];static bool last_download_retryable;
static const char*err="";static size_t prefix;static int status;
static int publish_stream(size_t n,int s){prefix=n;status=s;return 1;}
#include "range_download.h"
static void header(struct range_transfer*r,const char*s){assert(range_header((char*)s,1,strlen(s),r)==strlen(s));}
int main(int argc,char**argv){
 assert(argc==2);snprintf(stream_path,sizeof(stream_path),"%s",argv[1]);FILE*f=fopen(stream_path,"w+b");assert(f);
 unsigned char block[STREAM_BLOCK];memset(block,0x79,sizeof(block));
 struct range_transfer r={.file=f,.start=3*STREAM_BLOCK,.pos=3*STREAM_BLOCK,.published=3*STREAM_BLOCK,.end=4*STREAM_BLOCK};assert(ranges_init(&r.map,4*STREAM_BLOCK));
 assert(!fseek(f,(long)r.start,SEEK_SET));header(&r,"HTTP/1.1 200 OK\r\n");assert(!range_receive(block,1,sizeof(block),&r));assert(ftell(f)==(long)r.start);
 header(&r,"HTTP/1.1 206 Partial Content\r\n");header(&r,"Content-Range: bytes 196609-262143/262144\r\n");assert(!range_receive(block,1,sizeof(block),&r));
 header(&r,"Content-Range: bytes 196608-262143/262145\r\n");assert(!range_receive(block,1,sizeof(block),&r));
 header(&r,"Content-Range: bytes 196608-262143/262144\r\n");assert(range_receive(block,1,16384,&r)==16384);assert(!ranges_has(&r.map,r.start));
 assert(range_receive(block,1,49152,&r)==49152);assert(ranges_has(&r.map,r.start));assert(prefix==0&&status==0);assert(!range_receive(block,1,1,&r));
 struct stream_ranges published;assert(ranges_load(stream_path,262144,&published)==1);assert(ranges_end(&published,0)==0);assert(ranges_end(&published,196608)==262144);
 assert(ranges_request(stream_path,262144,65536));r.checked=0;assert(range_progress(&r,0,0,0,0)==1&&r.redirected);
 /* Filled demands are never re-downloaded; a newer missing block preempts. */
 assert(ranges_request(stream_path,262144,196608));r.checked=0;r.redirected=false;assert(!range_progress(&r,0,0,0,0));
 fclose(f);puts("Range response rejection, no partial/hole publication, latest-demand preemption: PASS");return 0;
}
