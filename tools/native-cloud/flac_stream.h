/* SPDX-License-Identifier: MIT. Never expose sparse reservation as audio.
 * Requires dr_flac types, available(), and monotonic clock_ms(). */
#include "stream_ranges.h"
struct flac_input {
 int fd;uint64_t pos,size,refill,minimum;const char*path;
 int (*pump)(void*);void*context;void (*buffer_event)(void*,bool);
 bool failed,interrupted,buffering,timed_out;
 uint64_t ready_from,ready_until,last_underrun,metadata_header,audio_bps;
};
static void flac_buffering(struct flac_input*i,bool value){
 if(i->buffering!=value){i->buffering=value;if(i->buffer_event)i->buffer_event(i->context,value);}
}
enum { FLAC_PAUSED=2, FLAC_SOFT_MS=3000, FLAC_STALL_MS=120000,
       FLAC_START_LEAD_MS=10000, FLAC_REFILL_LEAD_MS=60000 };
/* Prefer six seconds on a fast link. On a slower link allow a smaller
 * contiguous reserve after three seconds, still enough to prime PCM4.
 * Do not budget embedded art or padding as music. No PCM allocation here. */
static void flac_set_lead(struct flac_input*i,uint64_t first,unsigned rate,uint64_t frames){
 uint64_t bps=frames&&first<i->size?(i->size-first)*rate/frames:2*STREAM_BLOCK;
 i->audio_bps=frames&&first<i->size&&bps<=1048576?bps:0;
 i->minimum=bps<STREAM_BLOCK?STREAM_BLOCK:bps>1048576?1048576:bps;
 i->refill=bps*6;
 if(i->refill<262144)i->refill=262144;
 if(i->refill>4194304)i->refill=4194304;
}
static uint64_t flac_ahead(struct flac_input*i,uint64_t start,uint64_t n){
 return n<i->size-start?start+n:i->size;
}
/* If the link is slower than playback, build the missing lead
 * once instead of opening and draining the DAC every few seconds. Measure
 * only newly published contiguous data at the decoder, never a hole, the
 * length of a sparse file or network traffic from other requests. */
static uint64_t flac_extra_lead(const struct flac_input*i,uint64_t growth,uint64_t ms,bool prime){
 uint64_t bps=i->audio_bps,remaining=i->size-i->pos;
 if(!bps||remaining<bps*20||growth<2*STREAM_BLOCK||ms<FLAC_SOFT_MS)return 0;
 uint64_t delivered=growth*1000/ms;
 if(delivered>=bps)return 0;
 uint64_t lead=remaining*(bps-delivered)/bps+bps;
 /* This is a distance in the existing cache file, not a RAM allocation.
  * Keep the small startup budget. After an actual underrun allow time
  * to build a useful runway on high-bitrate, bandwidth-limited tracks. */
 uint64_t cap=prime?4u*1024*1024:12u*1024*1024;
 return lead>cap?cap:lead;
}
enum flac_fill {FLAC_READ,FLAC_START,FLAC_SEEK};
static int flac_wait_for(struct flac_input*i,uint64_t needed,bool verified,enum flac_fill kind){
 if(i->failed||i->interrupted)return 0; /* dr_flac can retry a short read */
 if(i->pos>i->size||needed>i->size){i->failed=true;return 0;}
 bool prime=kind!=FLAC_READ;
 uint64_t started=clock_ms(),progress=started,next_poll=0,previous=0;
 uint64_t baseline=UINT64_MAX;
 uint64_t target=prime?flac_ahead(i,i->pos,i->refill):needed,reserve=i->minimum;
 if(target<needed)target=needed;
 bool waiting=false;
 for(;;){
  int action=i->pump?i->pump(i->context):1;
  if(!action){i->interrupted=true;return 0;}
  uint64_t now=clock_ms();
  if(action==FLAC_PAUSED){baseline=UINT64_MAX;started=progress=now;usleep(20000);continue;}
  /* Blocks only become visible after flush and are immutable during this
   * decoder's lifetime. Keep pumping controls and always verify final state. */
  if(!verified&&!waiting&&i->pos>=i->ready_from&&target<=i->ready_until&&target<i->size){
   flac_buffering(i,false);return 1;
  }
  /* Pump pause/seek/stop at 20 ms, but avoid reopening three files this
   * often when waiting for another 64 KiB publication over PAN. */
  if(now<next_poll){usleep(20000);continue;}
  unsigned long received=0,total=0;int state=available(i->path,&received,&total);
  if(state<0||total!=i->size){i->failed=true;return 0;}
  struct stream_ranges map;int mapped=ranges_load(i->path,total,&map);
  if(mapped<0){i->failed=true;return 0;}
  uint64_t end=mapped&&!verified?ranges_end(&map,i->pos):received;
  if(baseline==UINT64_MAX)baseline=end;
  if(!verified&&!prime&&!waiting&&i->refill&&end<needed){
   target=flac_ahead(i,needed,i->refill);
   /* A second gap within two preferred windows indicates sustained
    * starvation. Re-open PCM4 less often, then relax after steady play. */
   reserve=reserve>524288?1048576:reserve*2;
   if(i->last_underrun&&i->pos>=i->last_underrun&&
      i->pos-i->last_underrun<2*i->refill)reserve*=2;
   i->last_underrun=i->pos;
  }
  bool ready=end>=target;
  /* Only relax the extra reserve. Never cross the first hole, a required
   * read or the completion/checksum barrier, even when the timer expires. */
  if(!verified&&i->refill&&reserve&&end>=needed&&now-started>=FLAC_SOFT_MS&&
     end>=flac_ahead(i,i->pos,reserve))ready=true;
  /* Extend only a real refill, never a seek. Reevaluate as speed
   * recovers. Neither deadline admits missing bytes. */
  if(ready&&!verified&&i->refill&&kind!=FLAC_SEEK&&end>baseline&&end<i->size&&
     now-started<(prime?FLAC_START_LEAD_MS:FLAC_REFILL_LEAD_MS)){
   uint64_t extra=flac_extra_lead(i,end-baseline,now-started,prime);
   if(extra&&end<flac_ahead(i,i->pos,extra))ready=false;
  }
  if(ready&&(!verified||state==1)){
   i->ready_from=mapped?i->pos:0;i->ready_until=end;flac_buffering(i,false);return 1;
  }
  if(state==1||(mapped&&!verified&&!ranges_request(i->path,total,end))){i->failed=true;return 0;}
  if(end>previous){previous=end;progress=now;}
  if(now-progress>=FLAC_STALL_MS){i->timed_out=i->failed=true;return 0;}
  waiting=true;next_poll=now+100;
  flac_buffering(i,true);usleep(20000);
 }
}
static int flac_wait(struct flac_input*i,uint64_t needed,bool verified){
 return flac_wait_for(i,needed,verified,FLAC_READ);
}
static int flac_prime(struct flac_input*i){
 i->last_underrun=0;
 return flac_wait_for(i,i->pos+(i->pos<i->size),false,FLAC_START);
}
static int flac_prime_seek(struct flac_input*i){
 i->last_underrun=0;
 return flac_wait_for(i,i->pos+(i->pos<i->size),false,FLAC_SEEK);
}
static size_t flac_read(void*opaque,void*out,size_t n){
 struct flac_input*i=opaque;if(i->pos>i->size){i->failed=true;return 0;}
 if(n>i->size-i->pos)n=(size_t)(i->size-i->pos);if(!n)return 0;
 if(!flac_wait(i,i->pos+n,false))return 0;
 size_t done=0;while(done<n){ssize_t got=pread(i->fd,(char*)out+done,n-done,(off_t)(i->pos+done));if(got<0&&errno==EINTR)continue;if(got<=0){i->failed=true;break;}done+=(size_t)got;}
 i->pos+=done;return done;
}
static drflac_bool32 flac_seek(void*opaque,int offset,drflac_seek_origin origin){
 struct flac_input*i=opaque;int64_t p=(origin==DRFLAC_SEEK_SET?0:origin==DRFLAC_SEEK_CUR?(int64_t)i->pos:(int64_t)i->size)+offset;
 if(p<0||(uint64_t)p>i->size)return DRFLAC_FALSE;i->pos=(uint64_t)p;return DRFLAC_TRUE;
}
static drflac_bool32 flac_tell(void*opaque,drflac_int64*pos){*pos=(drflac_int64)((struct flac_input*)opaque)->pos;return DRFLAC_TRUE;}
