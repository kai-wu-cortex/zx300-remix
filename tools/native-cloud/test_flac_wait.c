/* Deterministic, no device, audio hardware or wall-clock sleeps. */
#define _DEFAULT_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
#include "stream_ranges.h"
#define DR_FLAC_NO_OGG
#include "vendor/dr_flac.h"

static uint64_t tick,step,cancel_at,paused_until;
static unsigned long prefix,total,grow_from,link_bps;
static int status;
static unsigned polls,pumps,events,reads;
static bool filling;
static uint64_t clock_ms(void){return tick;}
static int available(const char*path,unsigned long*got,unsigned long*size){
 (void)path;polls++;*got=grow_from?grow_from+(unsigned long)(tick/1000)*STREAM_BLOCK:prefix;
 if(link_bps){
  uint64_t bytes=tick*link_bps/1000;
  *got=bytes>=total?total:(unsigned long)(bytes/STREAM_BLOCK)*STREAM_BLOCK;
 }
 *size=total;return status;
}
static int pump(void*context){
 (void)context;pumps++;
 if(tick>=cancel_at)return 0;
 if(tick<paused_until)return 2;
 return 1;
}
static void signal_buffer(void*context,bool value){
 (void)context;assert(filling!=value);events++;filling=value;
}
static void advance(unsigned us){
 assert(us&&us<=20000);tick+=step?step:us/1000;
 assert(tick<400000);
}
static int read_data(int fd,void*buf,size_t size,long offset){
 (void)fd;(void)buf;(void)offset;reads++;return (int)size;
}
#define usleep advance
#define pread read_data
#include "flac_stream.h"

static struct flac_input start(const char*path){
 tick=step=paused_until=link_bps=0;cancel_at=UINT64_MAX;
 grow_from=prefix=polls=pumps=events=reads=0;total=32*STREAM_BLOCK;status=0;filling=false;
 return (struct flac_input){.size=total,.path=path,.context=NULL,.pump=pump,.buffer_event=signal_buffer};
}
int main(int argc,char**argv){
 assert(argc==2);const char*path=argv[1];char buf[64];
 struct flac_input i=start(path);
 /* A large metadata block is neither music nor playable lead. */
 i.pos=16*STREAM_BLOCK;prefix=i.pos;
 flac_set_lead(&i,i.pos,44100,8*44100);
 assert(i.refill==12*STREAM_BLOCK&&i.minimum==2*STREAM_BLOCK);
 cancel_at=4000;
 assert(!flac_prime(&i)&&i.interrupted&&!i.failed&&!reads);
 assert(tick==4000&&events==1&&polls<50&&pumps>=200);
 i=start(path);i.pos=16*STREAM_BLOCK;prefix=i.pos+2*STREAM_BLOCK;
 flac_set_lead(&i,i.pos,44100,8*44100);
 assert(flac_prime(&i)&&tick==3000&&events==2&&!filling);
 assert(flac_read(&i,buf,sizeof(buf))==sizeof(buf)&&reads==1);
 /* Healthy startup and a last partial block impose no artificial wait. */
 i=start(path);prefix=12*STREAM_BLOCK;
 flac_set_lead(&i,0,44100,16*44100);
 assert(flac_prime(&i)&&!tick&&!events);
 i.pos=total-2;prefix=total;
 assert(flac_prime(&i)&&flac_read(&i,buf,sizeof(buf))==2&&!tick);
 /* A marginal PAN link delivers one block/s for 108 blocks of FLAC
  * consumed in 100s. The old 3s start ran dry partway through. */
 i=start(path);i.size=total=108*STREAM_BLOCK;grow_from=STREAM_BLOCK;
 flac_set_lead(&i,0,44100,100*44100);
 assert(flac_prime(&i)&&tick>=8000&&tick<=10000&&events==2);
 uint64_t started=tick;
 for(unsigned sec=1;sec<=100;sec++){
  tick=started+sec*1000;
  i.pos=(uint64_t)total*sec/100-64;
  assert(flac_read(&i,buf,64)==64&&tick==started+sec*1000);
 }
 assert(events==2);
 /* Reproduce a 24/48 stream at the player's measured average payload
  * rate. Feed only fully published blocks, consume at the mean bit rate.
  * Two refills, not a fresh PCM teardown every few seconds. */
 i=start(path);i.size=total=50507983;link_bps=130615;
 flac_set_lead(&i,0,48000,257909ull*48);
 assert(flac_prime(&i)&&tick<=10000&&events==2);
 for(unsigned ms=100;ms<=257900;ms+=100){
  tick+=100;
  i.pos=(uint64_t)total*ms/257909-64;
  uint64_t before=tick;
  assert(flac_read(&i,buf,64)==64&&tick-before<=60000);
 }
 fprintf(stderr,"24/48 simulated FLAC: %u refills, %llu ms total\n",events/2-1,(unsigned long long)tick);
 assert(!filling&&events<=6&&tick>=386000&&tick<394000);
 /* A long refill must respond to stop without waiting for its target. */
 i=start(path);i.size=total=50507983;link_bps=130615;cancel_at=21000;
 flac_set_lead(&i,0,48000,257909ull*48);
 assert(!flac_read(&i,buf,64)&&i.interrupted&&!i.failed&&tick==cancel_at&&!reads);
 /* Never hold playback indefinitely to meet a projected deficit. */
 i=start(path);i.size=total=300*STREAM_BLOCK;grow_from=STREAM_BLOCK;
 flac_set_lead(&i,0,44100,100*44100);
 assert(flac_prime(&i)&&tick<=10000&&tick>=8000);
 i=start(path);i.size=total=108*STREAM_BLOCK;grow_from=STREAM_BLOCK;
 flac_set_lead(&i,0,44100,100*44100);cancel_at=4100;
 assert(!flac_prime(&i)&&i.interrupted&&!i.failed&&tick==4100);
 i=start(path);i.size=total=108*STREAM_BLOCK;i.pos=grow_from=12*STREAM_BLOCK;
 flac_set_lead(&i,0,44100,100*44100);
 assert(flac_prime_seek(&i)&&tick==3000);
 /* One block per second, while decoded audio consumes two. A second
  * underrun extends the wait, but a new seek starts promptly again. */
 i=start(path);flac_set_lead(&i,0,44100,16*44100);
 i.pos=grow_from=4*STREAM_BLOCK;
 assert(flac_read(&i,buf,64)==64&&tick==4000);
 tick=0;i.pos=grow_from=8*STREAM_BLOCK;
 assert(flac_read(&i,buf,64)==64&&tick==8000);
 tick=0;grow_from=16*STREAM_BLOCK;
 drflac_int64 pos;assert(flac_seek(&i,(int)grow_from,DRFLAC_SEEK_SET));
 assert(flac_tell(&i,&pos)&&pos==(drflac_int64)grow_from);
 assert(flac_prime_seek(&i)&&tick==3000&&!i.last_underrun);
 tick=0;i.pos=grow_from=19*STREAM_BLOCK;
 assert(flac_read(&i,buf,64)==64&&tick==4000);
 /* The optional reserve can expire, never the bytes required for a read. */
 i=start(path);i.pos=prefix=4*STREAM_BLOCK;step=1000;
 flac_set_lead(&i,0,44100,16*44100);
 assert(!flac_read(&i,buf,sizeof(buf))&&i.timed_out&&i.failed&&!reads&&tick==120000);
 assert(!flac_read(&i,buf,sizeof(buf))&&tick==120000); /* dr_flac retry */
 /* A long pause is not a network failure. A seek/stop breaks the wait. */
 i=start(path);paused_until=140000;step=1000;cancel_at=145000;
 assert(!flac_read(&i,buf,sizeof(buf))&&i.interrupted&&!i.timed_out&&!i.failed&&!reads);
 assert(tick==cancel_at);
 /* A failed producer and final checksum error are permanent, not timeouts. */
 i=start(path);status=-1;
 assert(!flac_prime(&i)&&i.failed&&!i.timed_out&&!tick);
 i=start(path);prefix=total;step=1000;
 assert(!flac_wait(&i,total,true)&&i.timed_out&&tick==120000);
 i=start(path);prefix=total;status=1;
 assert(flac_wait(&i,total,true)&&!tick);
 /* A sparse island after the cursor cannot satisfy even an expired
  * reserve. Demand points at the hole, not the prefix or file size. */
 i=start(path);i.pos=16*STREAM_BLOCK;
 struct stream_ranges map;assert(ranges_init(&map,total));
 ranges_mark(&map,0,STREAM_BLOCK);ranges_mark(&map,i.pos+STREAM_BLOCK,total);
 assert(ranges_save(path,&map));prefix=STREAM_BLOCK;
 flac_set_lead(&i,0,44100,16*44100);cancel_at=4000;
 assert(!flac_prime(&i)&&i.interrupted&&!i.failed&&!reads);
 assert(ranges_requested(path,total)==i.pos);
 i=start(path);i.pos=16*STREAM_BLOCK;prefix=STREAM_BLOCK;
 ranges_mark(&map,i.pos,i.pos+STREAM_BLOCK);assert(ranges_save(path,&map));
 flac_set_lead(&i,0,44100,16*44100);
 assert(flac_prime(&i)&&!tick&&flac_read(&i,buf,sizeof(buf))==sizeof(buf));
 puts("FLAC startup, contiguous reserve, timeout, pause, cancellation and sparse demand passed");
 return 0;
}
