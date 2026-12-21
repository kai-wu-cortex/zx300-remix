/* SPDX-License-Identifier: MIT. Progressive FLAC, bounded PCM blocks. */
#define DR_FLAC_IMPLEMENTATION
#define DR_FLAC_NO_STDIO
#define DR_FLAC_NO_OGG
#include "vendor/dr_flac.h"
#include <math.h>
#include <stddef.h>
#include "flac_stream.h"
/* dr_flac keeps its frame buffer and the entire optional seek table in
 * one allocation. Budget for the largest valid native block (65535 frames,
 * 8 channels, 64-bit intermediates), decoder state and 4096 seek points.
 * Also cover simultaneous allocations if a frame exceeds STREAMINFO. */
enum { FLAC_PCM_BLOCK=512, FLAC_INDEX_POINTS=4096, FLAC_HEAP_MAX=4*1024*1024+128*1024 };
struct flac_heap {size_t used;bool denied;};
union flac_chunk {size_t bytes;max_align_t alignment;};
static void *flac_alloc(size_t n,void *opaque){
 struct flac_heap *heap=opaque;
 if(n>FLAC_HEAP_MAX-sizeof(union flac_chunk)||n+sizeof(union flac_chunk)>FLAC_HEAP_MAX-heap->used){
  heap->denied=true;return NULL;
 }
 union flac_chunk *chunk=malloc(sizeof(*chunk)+n);
 if(!chunk){heap->denied=true;return NULL;}
 chunk->bytes=sizeof(*chunk)+n;heap->used+=chunk->bytes;
 return chunk+1;
}
static void flac_release(void *ptr,void *opaque){
 if(!ptr)return;
 struct flac_heap *heap=opaque;
 union flac_chunk *chunk=(union flac_chunk*)ptr-1;
 heap->used-=chunk->bytes;free(chunk);
}
static size_t flac_decode_read(void *opaque,void *out,size_t n){
 struct flac_input *i=opaque;
 uint64_t pos=i->pos;
 size_t got=flac_read(i,out,n);
 /* Native metadata headers are four bytes, starting after "fLaC".
  * Present an oversized SEEKTABLE as equal-length padding in the decoder
  * view only. Keep all file offsets and the original digest intact.
  * dr_flac can seek by frame search without retaining the table. */
 if(i->metadata_header&&pos==i->metadata_header&&got==4){
  unsigned char *h=out;
  unsigned len=((unsigned)h[1]<<16)|((unsigned)h[2]<<8)|h[3];
  if((h[0]&127)==DRFLAC_METADATA_BLOCK_TYPE_SEEKTABLE &&
     len%DRFLAC_SEEKPOINT_SIZE_IN_BYTES==0 &&
     len>FLAC_INDEX_POINTS*DRFLAC_SEEKPOINT_SIZE_IN_BYTES)
   h[0]=(h[0]&128)|DRFLAC_METADATA_BLOCK_TYPE_PADDING;
  i->metadata_header=(h[0]&128)?0:pos+4+len;
 }
 return got;
}
static drflac *flac_open_stream(struct flac_input *i,struct flac_heap *heap){
 drflac_allocation_callbacks callbacks={.pUserData=heap,.onMalloc=flac_alloc,.onFree=flac_release};
 i->metadata_header=4;
 drflac *f=drflac_open(flac_decode_read,flac_seek,flac_tell,i,&callbacks);
 i->metadata_header=0;
 return f;
}
/* Match rust-lite/stock_flac.rs. Both sources deliver the same interleaved
 * left-justified S32 and share the existing controls and output loop. */
#include "stock_flac.h"
#ifdef ZX300_RUST_LITE
static size_t flac_read_at(void *opaque,uint64_t at,void *buf,size_t n){
 struct flac_input *i=opaque;
 if(at>i->size||n>i->size-at){i->failed=true;return 0;}
 i->pos=at;
 return flac_read(i,buf,n);
}
#endif
struct flac_source {
 struct zx_sf_info info;
 drflac *software;
#ifdef ZX300_RUST_LITE
 void *factory;
 bool reported;
#endif
};
static bool flac_source_open(struct flac_source *s,struct flac_input *i,struct flac_heap *heap){
#ifdef ZX300_RUST_LITE
 if(stock_codec){
  if(bluetooth)return false;
  s->factory=zx_sf_open(i,i->size,flac_read_at,&s->info);
  if(!s->factory)return false; /* Never silently switch decoders. */
  if(i->pos<s->info.firstFLACFramePosInBytes)i->pos=s->info.firstFLACFramePosInBytes;
  return true;
 }
#endif
 drflac *d=flac_open_stream(i,heap);
 if(!d)return false;
 s->software=d;
 s->info=(struct zx_sf_info){d->totalPCMFrameCount,d->firstFLACFramePosInBytes,
                             d->sampleRate,d->channels,d->bitsPerSample};
 return true;
}
static void flac_source_close(struct flac_source *s){
#ifdef ZX300_RUST_LITE
 if(s->factory){zx_sf_close(s->factory);s->factory=NULL;}
#endif
 if(s->software){drflac_close(s->software);s->software=NULL;}
}
static bool flac_source_seek(struct flac_source *s,uint64_t at){
#ifdef ZX300_RUST_LITE
 if(s->factory)return zx_sf_seek(s->factory,at)==1;
#endif
 return drflac_seek_to_pcm_frame(s->software,at)!=0;
}
static int flac_source_read(struct flac_source *s,int32_t *decoded){
#ifdef ZX300_RUST_LITE
 if(s->factory)return zx_sf_read(s->factory,decoded,FLAC_PCM_BLOCK);
#endif
 return (int)drflac_read_pcm_frames_s32(s->software,FLAC_PCM_BLOCK,decoded);
}
/* Resampler phase carries across blocks. The largest output occurs at
 * phase zero, at most six output pairs per input frame (8 kHz). */
static unsigned flac_bt_frames(unsigned rate){
 return (FLAC_PCM_BLOCK*48000u+rate-1)/rate;
}
static int32_t flac_clip(double x){return x>2147483647.0?INT32_MAX:x< -2147483648.0?INT32_MIN:(int32_t)x;}
/* FLAC channel order: L R C LFE rear/side. Normalize rather than clip a mix. */
static void flac_stereo(const int32_t*in,unsigned channels,int32_t*out){
 if(channels==1){out[0]=out[1]=in[0];return;}if(channels==2){out[0]=in[0];out[1]=in[1];return;}
 double l=in[0],r=in[1],gain=1;
 for(unsigned k=2;k<channels;k++){double w=k==3&&channels>=6?.25:.5;l+=(double)in[k]*w;r+=(double)in[k]*w;gain+=w;}
 out[0]=flac_clip(l/gain);out[1]=flac_clip(r/gain);
}
static void flac_mix_in_place(int32_t *pcm_block,unsigned frames,unsigned channels){
 /* Mono expands backwards, multichannel contracts forwards. */
 if(channels==1){
  for(unsigned n=frames;n>0;--n)flac_stereo(pcm_block+n-1,1,pcm_block+2*(n-1));
 }else if(channels>2){
  for(unsigned n=0;n<frames;++n)flac_stereo(pcm_block+n*channels,channels,pcm_block+n*2);
 }
}
struct flac_filter {double coeff[32],samples[2][32];unsigned at;};
static void flac_filter_init(struct flac_filter*f,unsigned rate){
 memset(f,0,sizeof(*f));double cut=.45*48000/rate,total=0;
 for(int i=0;i<32;i++){double x=i-15.5;f->coeff[i]=sin(2*3.141592653589793*cut*x)/(3.141592653589793*x)*(.54-.46*cos(2*3.141592653589793*i/31));total+=f->coeff[i];}
 for(int i=0;i<32;i++)f->coeff[i]/=total;
}
static void flac_filter_frame(struct flac_filter*f,int32_t*stereo){
 for(int ch=0;ch<2;ch++){f->samples[ch][f->at]=stereo[ch];double v=0;for(unsigned j=0;j<32;j++)v+=f->coeff[j]*f->samples[ch][(f->at+32-j)%32];stereo[ch]=flac_clip(v);}f->at=(f->at+1)%32;
}
struct flac_controls {bool paused,seek_pending,opening,resume_pending;uint64_t submitted,resume_frame;unsigned rate;long seek_ms;char line[256];size_t used;};
#include "remix_dsp.h"
static int flac_commands(void*opaque){
 struct flac_controls*c=opaque;char ch;
 while(read(0,&ch,1)==1){
  if(ch=='\n'){c->line[c->used]=0;c->used=0;long n;
   if(!strcmp(c->line,"stop")){stopping=1;break;}
   if(sscanf(c->line,"pause %ld",&n)==1){
    if(n&&!c->paused&&pcm&&c->rate&&!c->seek_pending){
     c->resume_frame=wired_played(c->submitted);
     c->resume_pending=c->resume_frame<c->submitted;
    }
    c->paused=n!=0;
    if(c->paused){wired_drop();if(bluetooth)bt_close();}
    else if(c->resume_pending){
     c->seek_ms=(long)(c->resume_frame*1000/c->rate);
     c->seek_pending=true;c->resume_pending=false;
    }
   }
   else if(remix_command(c->line)){}
   else if(player_pause_confirm(c->line,c->paused)){}
   else if(sscanf(c->line,"volume %ld",&n)==1&&n>=0&&n<=120)player_volume((int)n);
   else if(sscanf(c->line,"seek %ld",&n)==1&&n>=0&&n<=86400000){c->resume_pending=false;c->seek_ms=n;c->seek_pending=true;wired_drop();if(bluetooth)bt_close();}
  }else if(c->used<sizeof(c->line)-1)c->line[c->used++]=ch;else{stopping=1;break;}
 }
 if(stopping||(c->seek_pending&&!c->opening))return 0;
 return c->paused?FLAC_PAUSED:1;
}
static void flac_buffer_event(void*context,bool buffering){
 (void)context;
 if(buffering&&wired_refill()<0){mixer_error=true;stopping=1;return;}
 printf("{\"buffering\":%s}\n",buffering?"true":"false");
}
static void flac_error(const struct flac_input*i,bool format){
 if(stopping||i->interrupted)return;
 if(i->timed_out)puts("{\"bufferTimeout\":true}");
 else if(i->failed||!format)puts("{\"cacheError\":true}");
 else puts("{\"formatError\":true}");
}
static int play_flac(int fd,const char*path){
 unsigned long bytes=0,total=0;if(available(path,&bytes,&total)<0)return 1;
 struct flac_controls controls={0};
 struct flac_input input={.fd=fd,.size=total,.path=path,.pump=flac_commands,.context=&controls,.buffer_event=flac_buffer_event};
 /* Initial pause/seek commands must not interrupt metadata opening. */
 flac_commands(&controls);long initial_seek=controls.seek_pending?controls.seek_ms:0;controls.seek_pending=false;
 struct flac_heap heap={0};
 struct flac_source source={0};
 struct zx_sf_info *f=&source.info;
 controls.opening=true;bool opened=flac_source_open(&source,&input,&heap);controls.opening=false;
 if(input.failed||!opened||f->channels<1||f->channels>8||f->sampleRate<8000||f->sampleRate>192000||f->bitsPerSample>32){flac_source_close(&source);flac_error(&input,true);return !stopping;}
 unsigned rate=f->sampleRate,channels=f->channels,bits=f->bitsPerSample;uint64_t samples=0,last=0,seek_frame=(uint64_t)initial_seek*f->sampleRate/1000;int failed=0;
 flac_set_lead(&input,f->firstFLACFramePosInBytes,rate,f->totalPCMFrameCount);
 uint64_t lead=input.refill;
 if(!initial_seek&&!flac_prime(&input)){
  if(!controls.seek_pending){flac_error(&input,false);flac_source_close(&source);return !stopping;}
 }
 if(initial_seek&&!controls.seek_pending){controls.seek_ms=initial_seek;controls.seek_pending=true;}
 bool ranged_seek=false;controls.rate=rate;
 /* Dimensions checked above. Allocate once, never inside the audio loop.
  * Stereo wired playback uses 4 KiB of samples, with no duplicate mix. */
 int32_t decoded[FLAC_PCM_BLOCK*(channels<2?2:channels)];
 int16_t wire[bluetooth?flac_bt_frames(rate)*2:1];
 struct pcm_resampler rs={0};struct flac_filter filter;
 if(bluetooth&&rate>48000)flac_filter_init(&filter,rate);
 while(!stopping){
  controls.submitted=samples;
  flac_commands(&controls);
  if(controls.seek_pending){
   remix_discontinuity();
   az_epoch++;
   seek_frame=(uint64_t)controls.seek_ms*rate/1000;if(f->totalPCMFrameCount&&seek_frame>f->totalPCMFrameCount)seek_frame=f->totalPCMFrameCount;
   controls.seek_pending=false;input.interrupted=false;input.failed=input.timed_out=false;
   /* Reopening discards buffered old-position bytes. The range reader
    * waits for binary-search probes while the download is live. */
   unsigned long got=0,expected=0;int complete=available(path,&got,&expected)==1;
   struct stream_ranges map;int mapped=ranges_load(path,total,&map);if(mapped<0){failed=1;break;}
   uint64_t old_total=f->totalPCMFrameCount,old_first=f->firstFLACFramePosInBytes;
   flac_source_close(&source);input.pos=0;input.refill=0;controls.opening=true;opened=flac_source_open(&source,&input,&heap);controls.opening=false;samples=0;
   if(input.failed||!opened||f->sampleRate!=rate||f->channels!=channels||f->bitsPerSample!=bits||
      f->totalPCMFrameCount!=old_total||f->firstFLACFramePosInBytes!=old_first){failed=!stopping;flac_error(&input,true);break;}
   if(complete||mapped){
    if(flac_source_seek(&source,seek_frame)&&!input.failed&&!input.interrupted){samples=seek_frame;seek_frame=0;ranged_seek=mapped!=0;}
    else if(input.interrupted&&controls.seek_pending)continue;
    else {failed=!stopping;flac_error(&input,false);break;}
   }
   input.refill=lead;memset(&rs,0,sizeof(rs));if(bluetooth&&rate>48000)flac_filter_init(&filter,rate);
   /* Wait at the destination only, never build a lead for a binary-search probe. */
   if(!complete&&mapped&&input.pos<input.size&&!flac_prime_seek(&input)){
    if(controls.seek_pending)continue;
    failed=!stopping;flac_error(&input,false);break;
   }
  }
  if(stopping)break;uint64_t t=clock_ms();
  if(t-last>=250){uint64_t played=controls.resume_pending?controls.resume_frame:wired_played(samples);
   remix_report();
   printf("{\"elapsed\":%llu,\"paused\":%s,\"volume\":%d,\"rate\":%u,\"sourceRate\":%u,\"sourceBits\":%u,\"sourceChannels\":%u,\"outputBits\":%u}\n",(unsigned long long)((seek_frame>played?seek_frame:played)*1000/rate),controls.paused?"true":"false",volume,bluetooth?48000:rate,rate,bits,channels,bluetooth?16:32);
   struct stream_ranges map;
   if(ranges_load(path,total,&map)==1&&input.pos<=total){
    uint64_t end=ranges_end(&map,input.pos);
    printf("{\"tailReady\":%s,\"leadBytes\":%llu}\n",end==total?"true":"false",
           (unsigned long long)(end-input.pos));
   }else puts("{\"tailReady\":false,\"leadBytes\":null}");
   last=t;}
  if(controls.paused){usleep(10000);continue;}
  int count=flac_source_read(&source,decoded);
  if(heap.denied){failed=1;flac_error(&input,true);break;}
  if(input.interrupted&&controls.seek_pending)continue;
  if(input.failed){failed=1;flac_error(&input,false);break;}
  if(count<0||count>FLAC_PCM_BLOCK){failed=!stopping;flac_error(&input,true);break;}
  unsigned frames=(unsigned)count;
  if(!frames){if(!stopping&&samples<f->totalPCMFrameCount){failed=1;puts("{\"formatError\":true}");}else if(!stopping&&!ranged_seek&&!flac_wait(&input,input.size,true)){if(controls.seek_pending)continue;failed=!stopping;flac_error(&input,false);}break;}
#ifdef ZX300_RUST_LITE
  /* zx_sf_read checks decoded frame rate against STREAMINFO. Publish only
   * after the read and any asynchronous input errors have been checked. */
  if(source.factory&&!source.reported){
   printf("{\"stockFlac\":true,\"stockRate\":%u}\n",rate);source.reported=true;
  }
#endif
  if(seek_frame>samples){unsigned skip=seek_frame-samples<frames?(unsigned)(seek_frame-samples):frames;samples+=skip;frames-=skip;if(!frames)continue;memmove(decoded,decoded+skip*channels,frames*channels*sizeof(*decoded));}
  seek_frame=0;
  while(controls.paused&&!stopping&&!controls.seek_pending){flac_commands(&controls);usleep(10000);}
  if(stopping)break;if(controls.seek_pending)continue;
  flac_mix_in_place(decoded,frames,channels);
  int32_t *stereo=decoded;
  remix_block(stereo,frames,rate,32,channels,bluetooth);
  az_submit(stereo,frames,rate,channels,bits,1,
            f->totalPCMFrameCount?(unsigned)((uint64_t)total*8*rate/f->totalPCMFrameCount/1000):0);
  if(bluetooth){
   unsigned count=0;for(unsigned i=0;i<frames;i++){if(rate>48000)flac_filter_frame(&filter,stereo+2*i);int16_t pair[12];unsigned n=pcm_resample(&rs,rate,(int16_t)(stereo[2*i]>>16),(int16_t)(stereo[2*i+1]>>16),pair);for(unsigned k=0;k<n*2;k++)wire[count++]=pair[k];}
   if(bt_fd<0&&(pan_bluetooth?pan_bt_open():bt_open(48000))<0){puts("{\"transportError\":true}");failed=1;break;}
   for(unsigned i=0;i<count/2;){unsigned n=count/2-i;if(n>512)n=512;int done=pan_bluetooth?pan_bt_write(wire+i*2,n,2,48000,volume):bt_write(wire+i*2,n,2,48000,volume);if(done<0){puts("{\"transportError\":true}");failed=1;break;}i+=done;}if(failed)break;
  }else{
   if(!pcm){if(open_pcm_format(rate,SND_PCM_FORMAT_S32_LE)<0){puts("{\"formatError\":true}");failed=1;break;}}
   if(wired_submit(stereo,frames)<0){failed=1;break;}
  }
  samples+=frames;
 }
 if(!stopping&&!failed&&wired_finish()<0)failed=1;
 flac_buffering(&input,false);flac_source_close(&source);return failed;
}
