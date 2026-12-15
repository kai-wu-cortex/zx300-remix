/* SPDX-License-Identifier: MIT. Progressive FLAC, bounded PCM blocks. */
#define DR_FLAC_IMPLEMENTATION
#define DR_FLAC_NO_STDIO
#define DR_FLAC_NO_OGG
#include "vendor/dr_flac.h"
#include <math.h>
#include "flac_stream.h"
static int32_t flac_clip(double x){return x>2147483647.0?INT32_MAX:x< -2147483648.0?INT32_MIN:(int32_t)x;}
/* FLAC channel order: L R C LFE rear/side. Normalize rather than clip a mix. */
static void flac_stereo(const int32_t*in,unsigned channels,int32_t*out){
 if(channels==1){out[0]=out[1]=in[0];return;}if(channels==2){out[0]=in[0];out[1]=in[1];return;}
 double l=in[0],r=in[1],gain=1;
 for(unsigned k=2;k<channels;k++){double w=k==3&&channels>=6?.25:.5;l+=(double)in[k]*w;r+=(double)in[k]*w;gain+=w;}
 out[0]=flac_clip(l/gain);out[1]=flac_clip(r/gain);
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
 controls.opening=true;drflac*f=drflac_open(flac_read,flac_seek,flac_tell,&input,NULL);controls.opening=false;
 if(input.failed||!f||f->channels<1||f->channels>8||f->sampleRate<8000||f->sampleRate>192000||f->bitsPerSample>32){if(f)drflac_close(f);flac_error(&input,true);return 1;}
 unsigned rate=f->sampleRate,channels=f->channels,bits=f->bitsPerSample;uint64_t samples=0,last=0,seek_frame=(uint64_t)initial_seek*f->sampleRate/1000;int failed=0;
 flac_set_lead(&input,f->firstFLACFramePosInBytes,rate,f->totalPCMFrameCount);
 uint64_t lead=input.refill;
 if(!initial_seek&&!flac_prime(&input)){
  if(!controls.seek_pending){flac_error(&input,false);drflac_close(f);return !stopping;}
 }
 if(initial_seek&&!controls.seek_pending){controls.seek_ms=initial_seek;controls.seek_pending=true;}
 bool ranged_seek=false;controls.rate=rate;
 int32_t decoded[512*8],stereo[512*2];int16_t wire[3072*2];struct pcm_resampler rs={0};struct flac_filter filter;flac_filter_init(&filter,rate);
 while(!stopping){
  controls.submitted=samples;
  flac_commands(&controls);
  if(controls.seek_pending){
   az_epoch++;
   seek_frame=(uint64_t)controls.seek_ms*rate/1000;if(f->totalPCMFrameCount&&seek_frame>f->totalPCMFrameCount)seek_frame=f->totalPCMFrameCount;
   controls.seek_pending=false;input.interrupted=false;input.failed=input.timed_out=false;
   /* Reopening discards buffered old-position bytes. Range-aware callbacks
    * let dr_flac use its seek table/binary search while the download is live. */
   unsigned long got=0,expected=0;int complete=available(path,&got,&expected)==1;
   struct stream_ranges map;int mapped=ranges_load(path,total,&map);if(mapped<0){failed=1;break;}
   drflac_close(f);input.pos=0;input.refill=0;controls.opening=true;f=drflac_open(flac_read,flac_seek,flac_tell,&input,NULL);controls.opening=false;samples=0;
   if(input.failed||!f){failed=!stopping;flac_error(&input,true);break;}
   if(complete||mapped){
    if(drflac_seek_to_pcm_frame(f,seek_frame)&&!input.failed&&!input.interrupted){samples=seek_frame;seek_frame=0;ranged_seek=mapped!=0;}
    else if(input.interrupted&&controls.seek_pending)continue;
    else {failed=!stopping;flac_error(&input,false);break;}
   }
   input.refill=lead;memset(&rs,0,sizeof(rs));flac_filter_init(&filter,rate);
   /* Wait at the destination only, never build a lead for a binary-search probe. */
   if(!complete&&mapped&&input.pos<input.size&&!flac_prime(&input)){
    if(controls.seek_pending)continue;
    failed=!stopping;flac_error(&input,false);break;
   }
  }
  if(stopping)break;uint64_t t=clock_ms();
  if(t-last>=250){uint64_t played=controls.resume_pending?controls.resume_frame:wired_played(samples);
   printf("{\"elapsed\":%llu,\"paused\":%s,\"volume\":%d,\"rate\":%u,\"sourceRate\":%u,\"sourceBits\":%u,\"sourceChannels\":%u,\"outputBits\":%u}\n",(unsigned long long)((seek_frame>played?seek_frame:played)*1000/rate),controls.paused?"true":"false",volume,bluetooth?48000:rate,rate,bits,channels,bluetooth?16:32);
   struct stream_ranges map;bool tail=ranges_load(path,total,&map)==1&&ranges_end(&map,input.pos)==total;printf("{\"tailReady\":%s}\n",tail?"true":"false");last=t;}
  if(controls.paused){usleep(10000);continue;}
  unsigned frames=(unsigned)drflac_read_pcm_frames_s32(f,512,decoded);
  if(input.interrupted&&controls.seek_pending)continue;
  if(input.failed){failed=1;flac_error(&input,false);break;}
  if(!frames){if(!stopping&&samples<f->totalPCMFrameCount){failed=1;puts("{\"formatError\":true}");}else if(!stopping&&!ranged_seek&&!flac_wait(&input,input.size,true)){if(controls.seek_pending)continue;failed=!stopping;flac_error(&input,false);}break;}
  if(seek_frame>samples){unsigned skip=seek_frame-samples<frames?(unsigned)(seek_frame-samples):frames;samples+=skip;frames-=skip;if(!frames)continue;memmove(decoded,decoded+skip*channels,frames*channels*sizeof(*decoded));}
  seek_frame=0;
  while(controls.paused&&!stopping&&!controls.seek_pending){flac_commands(&controls);usleep(10000);}
  if(stopping)break;if(controls.seek_pending)continue;
  for(unsigned i=0;i<frames;i++)flac_stereo(decoded+i*channels,channels,stereo+i*2);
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
 flac_buffering(&input,false);drflac_close(f);return failed;
}
