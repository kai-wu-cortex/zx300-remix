/* SPDX-License-Identifier: MIT. Never expose sparse reservation as audio.
 * Requires dr_flac types, available(), and monotonic clock_ms(). */
#include "stream_ranges.h"
struct flac_input {
 int fd;uint64_t pos,size,refill;const char*path;
 int (*pump)(void*);void*context;void (*buffer_event)(void*,bool);
 bool failed,interrupted,buffering;
 uint64_t ready_from,ready_until;
};
static void flac_buffering(struct flac_input*i,bool value){
 if(i->buffering!=value){i->buffering=value;if(i->buffer_event)i->buffer_event(i->context,value);}
}
static int flac_wait(struct flac_input*i,uint64_t needed,bool verified){
 uint64_t deadline=clock_ms()+120000,target=needed;unsigned long previous=0;bool waiting=false;
 for(;;){
  if(i->pump&&!i->pump(i->context)){i->interrupted=true;return 0;}
  /* Blocks only become visible after flush and are immutable during this
   * decoder's lifetime. Keep pumping controls and always verify final state. */
  if(!verified&&!waiting&&i->pos>=i->ready_from&&needed<=i->ready_until&&needed<i->size){
   flac_buffering(i,false);return 1;
  }
  unsigned long received=0,total=0;int state=available(i->path,&received,&total);
  if(state<0||total!=i->size||needed>total){i->failed=true;return 0;}
  struct stream_ranges map;int mapped=ranges_load(i->path,total,&map);
  if(mapped<0){i->failed=true;return 0;}
  if(mapped&&!verified){
   uint64_t end=ranges_end(&map,i->pos);
   if(!waiting&&end<needed){target=needed+(i->refill<i->size-needed?i->refill:i->size-needed);waiting=true;}
   if(end>=target){i->ready_from=i->pos;i->ready_until=end;flac_buffering(i,false);return 1;}
   /* Request the first missing block in this read, not the file prefix. Reads
    * stay small; the worker continues ahead on the same HTTPS connection. */
   if(state==1||!ranges_request(i->path,total,end)){i->failed=true;return 0;}
   if(end!=previous){previous=(unsigned long)end;deadline=clock_ms()+120000;}
   if(clock_ms()>=deadline){i->failed=true;return 0;}
   flac_buffering(i,true);usleep(20000);continue;
  }
  /* After an underrun, build a useful lead rather than resume every tiny read.
   * This is a disk availability threshold, never an allocation of refill bytes. */
  if(!verified&&!waiting&&received<needed){target=needed+(i->refill<i->size-needed?i->refill:i->size-needed);waiting=true;}
  if(received>=target&&(!verified||state==1)){i->ready_from=0;i->ready_until=received;flac_buffering(i,false);return 1;}
  if(state==1){i->failed=true;return 0;}
  if(received!=previous){previous=received;deadline=clock_ms()+120000;}
  if(clock_ms()>=deadline){i->failed=true;return 0;}
  flac_buffering(i,true);usleep(20000);
 }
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
