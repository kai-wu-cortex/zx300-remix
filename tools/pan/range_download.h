/* SPDX-License-Identifier: MIT. Single persistent HTTPS connection; demand first.
 * Included by cloud_music.c after the sequential downloader. */
#include "../native-cloud/stream_ranges.h"
#include <stdlib.h>
struct range_transfer {
 FILE*file;struct stream_ranges map;uint64_t start,pos,end,published,checked,prefix;
 long status;bool valid,redirected,io_error,paused;
 const char *hold;
};
static bool range_held(const struct range_transfer *r){
 return r->hold&&*r->hold&&!access(r->hold,F_OK);
}
static uint64_t range_clock(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
/* One monotonic budget per track, including seeks, reconnects and backoff.
 * Allow 24 KiB/s plus two minutes of overhead, within 30 min to 6 h.
 * ranges_init has already bounded total to CLOUD_AUDIO_MAX. */
static uint64_t range_budget_ms(uint64_t total){
 const uint64_t rate=24u*1024u;
 uint64_t seconds=(total+rate-1)/rate+120;
 if(seconds<1800)seconds=1800;
 if(seconds>21600)seconds=21600;
 return seconds*1000;
}
static size_t range_header(char*data,size_t n,size_t m,void*opaque){
 struct range_transfer*r=opaque;if(n&&m>SIZE_MAX/n)return 0;size_t size=n*m;if(size>=256)return size;
 char line[256];memcpy(line,data,size);line[size]=0;long status;
 if(sscanf(line,"HTTP/%*s %ld",&status)==1){r->status=status;r->valid=false;}
 else if(!strncasecmp(line,"Content-Range:",14)){
  unsigned long long a,b,total;char extra;
  r->valid=sscanf(line+14," bytes %llu-%llu/%llu %c",&a,&b,&total,&extra)==3&&a==r->start&&b+1==r->end&&total==r->map.total&&a<=b;
 }
 return size;
}
static int range_publish(struct range_transfer*r){
 uint64_t end=r->pos==r->map.total?r->pos:r->pos/STREAM_BLOCK*STREAM_BLOCK;
 if(end<=r->published)return 1;
 if(fflush(r->file)){r->io_error=true;return 0;}
 ranges_mark(&r->map,r->published,end);r->published=end;
 /* cache_song already published the zero prefix. While filling an island
  * after a seek, only the bitmap changes. Avoid repeated FAT renames and
  * resume scanning at the first hole when the gap is filled. */
 uint64_t prefix=ranges_end(&r->map,r->prefix);
 if(!ranges_save(stream_path,&r->map)||
    (prefix!=r->prefix&&!publish_stream((size_t)prefix,0))){r->io_error=true;return 0;}
 r->prefix=prefix;
 return 1;
}
static size_t range_receive(void*data,size_t n,size_t m,void*opaque){
 struct range_transfer*r=opaque;if(cancelled||r->status!=206||!r->valid)return 0;
 if(n&&m>SIZE_MAX/n)return 0;size_t size=n*m;if(r->pos>r->end||size>r->end-r->pos)return 0;
 /* HTTPS callbacks need not line up with the publication boundary. Keep
  * the partial next block in stdio, instead of flushing its first bytes on
  * every 64 KiB crossing. A retry/seek still uses the exact file offset. */
 size_t done=0;
 while(done<size){
  size_t piece=STREAM_BLOCK-(size_t)(r->pos%STREAM_BLOCK);
  if(piece>size-done)piece=size-done;
  if(fwrite((const unsigned char*)data+done,1,piece,r->file)!=piece){r->io_error=true;return 0;}
  r->pos+=piece;done+=piece;
  if((r->pos%STREAM_BLOCK==0||r->pos==r->map.total)&&!range_publish(r))return 0;
 }
 return size;
}
static uint64_t range_demand(const struct range_transfer*r){
 uint64_t p=ranges_requested(stream_path,r->map.total);
 return p<r->map.total&&!ranges_has(&r->map,p)?p:r->map.total;
}
static int range_progress(void*opaque,curl_off_t dt,curl_off_t dn,curl_off_t ut,curl_off_t un){
 (void)dt;(void)dn;(void)ut;(void)un;struct range_transfer*r=opaque;if(cancelled)return 1;
 uint64_t now=range_clock();if(now-r->checked<50)return 0;r->checked=now;
 /* Close this transfer cooperatively. Holding a TLS connection or suspending
  * the whole worker can keep a lock busy and consume a network timeout. */
 if(range_held(r)){r->paused=true;return 1;}
 uint64_t p=range_demand(r);
 /* A decoder asks for whole blocks. The current one may begin before
  * the exact HTTP retry offset and still be served by this transfer. */
 if(p<r->map.total&&(p<r->published||p>=r->end||p>r->pos+2*STREAM_BLOCK)){
  r->redirected=true;return 1;
 }
 return 0;
}
static int fetch_ranges(const char*url,FILE*file,size_t total){
 struct range_transfer r={.file=file};if(!ranges_init(&r.map,total)||!ranges_save(stream_path,&r.map))return 0;
 CURL*c=curl_easy_init();if(!c)return 0;int ok=0;unsigned failures=0;
 r.hold=getenv("ZX300_STREAM_PAUSE");
 uint64_t deadline=range_clock()+range_budget_ms(total);
 curl_easy_setopt(c,CURLOPT_URL,url);
#ifndef CLOUD_HOST_TEST
 pan_download_socket(c,stream_flac);
#endif
 curl_easy_setopt(c,CURLOPT_PROXY,"");curl_easy_setopt(c,CURLOPT_PROTOCOLS_STR,"https");
 curl_easy_setopt(c,CURLOPT_FOLLOWLOCATION,0L);curl_easy_setopt(c,CURLOPT_SSL_VERIFYPEER,1L);curl_easy_setopt(c,CURLOPT_SSL_VERIFYHOST,2L);
 curl_easy_setopt(c,CURLOPT_CAINFO,ROOT "/ca.pem");curl_easy_setopt(c,CURLOPT_IPRESOLVE,CURL_IPRESOLVE_V4);
 curl_easy_setopt(c,CURLOPT_CONNECTTIMEOUT,15L);curl_easy_setopt(c,CURLOPT_LOW_SPEED_LIMIT,512L);curl_easy_setopt(c,CURLOPT_LOW_SPEED_TIME,20L);
 curl_easy_setopt(c,CURLOPT_NOSIGNAL,1L);curl_easy_setopt(c,CURLOPT_NOPROGRESS,0L);
 curl_easy_setopt(c,CURLOPT_USERAGENT,"ZX300-PAN/0.1");curl_easy_setopt(c,CURLOPT_REFERER,"https://music.163.com/");
 curl_easy_setopt(c,CURLOPT_HEADERFUNCTION,range_header);curl_easy_setopt(c,CURLOPT_HEADERDATA,&r);
 curl_easy_setopt(c,CURLOPT_WRITEFUNCTION,range_receive);curl_easy_setopt(c,CURLOPT_WRITEDATA,&r);
 curl_easy_setopt(c,CURLOPT_XFERINFOFUNCTION,range_progress);curl_easy_setopt(c,CURLOPT_XFERINFODATA,&r);
 while(!cancelled&&range_clock()<deadline){
  if(r.paused||range_held(&r)){
   uint64_t since=range_clock();
   while(!cancelled&&range_held(&r))usleep(100000);
   deadline+=range_clock()-since;
   r.paused=false;
   if(cancelled)break;
  }
  uint64_t demand=range_demand(&r);
  uint64_t block=ranges_next(&r.map,demand<total?demand:r.pos);
  if(block==total){ok=1;break;}
  /* Keep an unfinished block only while this worker is still filling it.
   * A retry starts at the next unwritten byte, even after a zero-byte
   * failure. The bitmap and publication boundary remain block-aligned. */
  if(r.pos/STREAM_BLOCK!=block/STREAM_BLOCK)r.pos=block;
  r.start=r.pos;r.published=block;
  r.end=block+STREAM_BLOCK;while(r.end<total&&!ranges_has(&r.map,r.end))r.end+=STREAM_BLOCK;if(r.end>total)r.end=total;
  r.status=0;r.valid=false;r.redirected=false;r.checked=0;
  if(fseek(file,(long)r.start,SEEK_SET)){err="cache_write_failed";break;}
  char range[64];snprintf(range,sizeof(range),"%llu-%llu",(unsigned long long)r.start,(unsigned long long)r.end-1);
  uint64_t now=range_clock();if(now>=deadline){err="audio_download_timeout";break;}
  /* Never set a zero (unlimited) timeout, nor round the remaining budget up. */
  if(curl_easy_setopt(c,CURLOPT_RANGE,range)!=CURLE_OK||
     curl_easy_setopt(c,CURLOPT_TIMEOUT_MS,(long)(deadline-now))!=CURLE_OK){
   err="audio_download_failed";last_download_retryable=false;break;
  }
  CURLcode result=curl_easy_perform(c);
  if(r.io_error){err="cache_write_failed";break;}
  if(r.paused||r.redirected)continue;
  if(result==CURLE_OK&&r.status==206&&r.valid){
   if(r.pos==r.end){failures=0;continue;}
   /* A short Content-Length can end cleanly before Content-Range does. */
   result=CURLE_PARTIAL_FILE;
  }
  bool retry=result==CURLE_OPERATION_TIMEDOUT||result==CURLE_COULDNT_CONNECT||result==CURLE_COULDNT_RESOLVE_HOST||result==CURLE_INTERFACE_FAILED||result==CURLE_GOT_NOTHING||result==CURLE_SSL_CONNECT_ERROR||result==CURLE_RECV_ERROR||result==CURLE_SEND_ERROR||result==CURLE_PARTIAL_FILE||r.status==429||r.status==502||r.status==503||r.status==504;
  last_download_retryable=retry||r.status==401||r.status==403;
  if(!retry||++failures>=8){err=r.status==200||r.status==206?"audio_range_rejected":"audio_download_failed";break;}
  for(unsigned i=0;i<10&&!cancelled;i++){
   /* No live connection to preserve. Even a nearby seek takes priority. */
   demand=range_demand(&r);
   if(demand<total&&demand/STREAM_BLOCK!=r.pos/STREAM_BLOCK)break;
   now=range_clock();if(now>=deadline)break;
   usleep((unsigned)(deadline-now<100?deadline-now:100)*1000);
  }
 }
 if(cancelled)err="request_cancelled";
 else if(!ok&&range_clock()>=deadline){err="audio_download_timeout";last_download_retryable=false;}
 curl_easy_cleanup(c);return ok;
}
