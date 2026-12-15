/* Play an actual 24/96 FLAC through the production control loop, using
 * a deterministic disk publisher, clock and PCM sinks. No audio device. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "stream_ranges.h"
#include "pcm_resample.h"
#ifdef _WIN32
#include <io.h>
#endif

enum scenario { SLOW, TIMEOUT, STOP, PAUSE_SEEK, BAD_DIGEST, BT, LOCAL };
static struct {
 enum scenario scenario;
 uint64_t tick;
 unsigned opens,frames,burst,waits,polls,timeouts,errors,stage,rate;
 unsigned long size,published;
 FILE *source,*reference;
 const char *commands;
} run;
static bool stopping,bluetooth,pan_bluetooth,mixer_error,pcm;
static unsigned az_epoch;
static int volume,bt_fd;
static uint64_t clock_ms(void){return run.tick;}
static void sleep_fake(unsigned us){run.tick+=us/1000;assert(us&&run.tick<200000);}
static int available(const char*path,unsigned long*bytes,unsigned long*total){
 assert(++run.polls<3000);
 unsigned long n=STREAM_BLOCK;
 if(run.scenario==SLOW)n+=STREAM_BLOCK*(unsigned long)(run.tick/580);
 if(run.scenario==PAUSE_SEEK&&run.tick>=141000)n=run.size;
 if(run.scenario==BAD_DIGEST||run.scenario==BT||run.scenario==LOCAL)n=run.size;
 if(n>run.size)n=run.size;
 if(n!=run.published){
  struct stream_ranges map;assert(ranges_init(&map,run.size));
  ranges_mark(&map,0,n);assert(ranges_save(path,&map));run.published=n;
 }
 *bytes=n;*total=run.size;
 if(run.scenario==BAD_DIGEST)return run.frames>=288000?-1:0;
 return n==run.size;
}
static int read_fake(int fd,char*buf,size_t len){
 assert(!fd&&len==1);
 if(!*run.commands){
  if(run.scenario==STOP&&run.stage==0&&run.tick>=440){run.commands="stop\n";run.stage++;}
  else if(run.scenario==PAUSE_SEEK&&run.stage==0&&run.tick>=400){run.commands="pause 1\npause-confirm 1\n";run.stage++;}
  else if(run.scenario==PAUSE_SEEK&&run.stage==1&&run.tick>=140000){run.commands="seek 2000\npause 0\n";run.stage++;}
  else return -1;
 }
 *buf=*run.commands++;return 1;
}
static int pread_fake(int fd,void*dst,size_t len,long offset){
 (void)fd;assert(offset>=0&&offset+len<=run.published);
 assert(!fseek(run.source,offset,SEEK_SET));return (int)fread(dst,1,len,run.source);
}
static int event(const char*s){
 if(strstr(s,"bufferTimeout"))run.timeouts++;
 else if(strstr(s,"cacheError"))run.errors++;
 else assert(0);
 return 0;
}
static int progress(const char*format,...){(void)format;return 0;}
static bool player_pause_confirm(const char*s,bool paused){
 if(strcmp(s,"pause-confirm 1"))return false;
 assert(paused&&!pcm);return true;
}
static void player_volume(int v){volume=v;}
static void wired_drop(void){pcm=false;}
static int wired_refill(void){
 if(pcm)assert(run.burst>=96000); /* no reopen per packet or per single block */
 wired_drop();run.waits++;return 0;
}
static int wired_finish(void){return 0;}
static uint64_t wired_played(uint64_t n){return n;}
#define SND_PCM_FORMAT_S32_LE 32
static int open_pcm_format(int rate,int format){
 assert(!bluetooth&&rate==(int)run.rate&&format==32&&!pcm);
 if(run.scenario==SLOW&&run.opens==0)assert(run.tick<6000&&run.published<run.size);
 pcm=true;run.burst=0;run.opens++;return 0;
}
static int wired_submit(int32_t*data,unsigned n){
 assert(pcm&&n>0&&n<=512);int32_t ref[1024];
 assert(fread(ref,8,n,run.reference)==n&&!memcmp(ref,data,n*8));
 run.burst+=n;run.frames+=n;run.tick+=n/96;return (int)n;
}
static void bt_close(void){bt_fd=-1;}
static int bt_open(int rate){assert(bluetooth&&rate==48000);bt_fd=1;return 0;}
static int bt_write(const int16_t*p,int n,int channels,int rate,int gain){
 (void)p;(void)gain;assert(bt_fd==1&&n>0&&n<=512&&channels==2&&rate==48000);
 run.frames+=n;return n;
}
#define pan_bt_open() bt_open(48000)
#define pan_bt_write bt_write
#define az_submit(...) ((void)0)
#define read read_fake
#define pread pread_fake
#define usleep sleep_fake
#define puts event
#define printf progress
#include "flac_player.h"
#undef puts
#undef printf
static void scratch_tests(void){
 int32_t src[512*8],inplace[512*8],reference[512*2];
 for(unsigned i=0;i<512*8;i++)src[i]=(int32_t)(i*2654435761u);
 for(unsigned channels=1;channels<=8;channels++){
  memcpy(inplace,src,sizeof(src));
  for(unsigned i=0;i<512;i++)flac_stereo(src+channels*i,channels,reference+i*2);
  flac_mix_in_place(inplace,512,channels);
  assert(!memcmp(inplace,reference,sizeof(reference)));
 }
 unsigned rates[]={8000,11025,16000,44100,48000,88200,96000,176400,192000};
 for(unsigned i=0;i<sizeof(rates)/sizeof(*rates);i++){
  unsigned rate=rates[i];struct pcm_resampler rs={.primed=true};
  for(unsigned block=0;block<50;block++){
   unsigned n=0;
   for(unsigned k=0;k<512;k++){int16_t pair[12];n+=pcm_resample(&rs,rate,0,0,pair);}
   assert(n<=flac_bt_frames(rate));
  }
 }
 struct flac_heap heap={0};
 void *p=flac_alloc(128,&heap);
 assert(p&&!heap.denied&&heap.used>=128);
 assert(!flac_alloc(FLAC_HEAP_MAX-64,&heap)&&heap.denied);
 assert(!flac_alloc(SIZE_MAX,&heap));
 flac_release(p,&heap);assert(!heap.used);
}
static void local_track(char **argv){
 run.scenario=LOCAL;run.rate=(unsigned)atoi(argv[4]);run.commands="";
 run.source=fopen(argv[1],"rb");run.reference=fopen(argv[2],"rb");assert(run.source&&run.reference);
 fseek(run.source,0,SEEK_END);run.size=(unsigned long)ftell(run.source);
 unsigned points=(unsigned)atoi(argv[5]);
 if(points){
  struct flac_input input={.fd=1,.path=argv[3],.size=run.size};
  struct flac_heap heap={0};
  drflac *f=flac_open_stream(&input,&heap);
  assert(f&&!heap.denied&&f->seekpointCount==(points>FLAC_INDEX_POINTS?0:points));
  assert(heap.used<256*1024);
  printf("FLAC %u index entries, %u retained, %zu bytes of decoder heap\n",points,f->seekpointCount,heap.used);
  drflac_close(f);assert(!heap.used);
  run.commands="seek 2000\n";assert(!fseek(run.reference,2*96000*8,SEEK_SET));
 }
 assert(!play_flac(1,argv[3])&&run.opens==1&&run.frames==run.rate);
 assert(fgetc(run.reference)==EOF);
 fclose(run.source);fclose(run.reference);
}
int main(int argc,char**argv){
 if(argc==6){local_track(argv);return 0;}
 assert(argc==4);
 scratch_tests();
 for(enum scenario s=SLOW;s<=BT;s++){
  memset(&run,0,sizeof(run));run.scenario=s;run.rate=96000;run.commands="seek 0\npause 0\n";
  stopping=pcm=false;bt_fd=-1;bluetooth=s==BT;
  run.source=fopen(argv[1],"rb");run.reference=fopen(argv[2],"rb");assert(run.source&&run.reference);
  fseek(run.source,0,SEEK_END);run.size=(unsigned long)ftell(run.source);
  if(s==PAUSE_SEEK)assert(!fseek(run.reference,2*96000*8,SEEK_SET));
  int failed=play_flac(1,argv[3]);
  assert(failed==(s==TIMEOUT||s==BAD_DIGEST));
  assert(run.timeouts==(s==TIMEOUT)&&run.errors==(s==BAD_DIGEST));
  if(s==SLOW){
   assert(run.frames==288000&&run.opens==2&&run.waits==run.opens);
   printf("FLAC slow PAN: %u exact PCM frames in %u bursts, %u status polls\n",run.frames,run.opens,run.polls);
  }
  if(s==PAUSE_SEEK)assert(run.stage==2&&run.frames==96000&&run.opens==1);
  if(s==TIMEOUT)assert(run.tick==120000&&!run.opens);
  if(s==STOP)assert(stopping&&run.tick==440&&!run.opens);
  if(s==BT)assert(run.frames==144000&&!run.opens);
  fclose(run.source);fclose(run.reference);
 }
 puts("FLAC play loop, timeout event, stop, pause/seek, checksum failure and BT resampling passed");
 return 0;
}
