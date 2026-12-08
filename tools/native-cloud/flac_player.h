/* SPDX-License-Identifier: MIT. Fully verified FLAC, bounded PCM blocks. */
#define DR_FLAC_IMPLEMENTATION
#define DR_FLAC_NO_STDIO
#define DR_FLAC_NO_OGG
#include "vendor/dr_flac.h"
#include <math.h>
struct flac_input {int fd;uint64_t pos,size;};
static size_t flac_read(void*opaque,void*out,size_t n){struct flac_input*i=opaque;if(n>i->size-i->pos)n=(size_t)(i->size-i->pos);ssize_t got=pread(i->fd,out,n,(off_t)i->pos);if(got<=0)return 0;i->pos+=got;return (size_t)got;}
static drflac_bool32 flac_seek(void*opaque,int offset,drflac_seek_origin origin){struct flac_input*i=opaque;int64_t p=(origin==DRFLAC_SEEK_SET?0:origin==DRFLAC_SEEK_CUR?(int64_t)i->pos:(int64_t)i->size)+offset;if(p<0||(uint64_t)p>i->size)return DRFLAC_FALSE;i->pos=(uint64_t)p;return DRFLAC_TRUE;}
static drflac_bool32 flac_tell(void*opaque,drflac_int64*pos){*pos=(drflac_int64)((struct flac_input*)opaque)->pos;return DRFLAC_TRUE;}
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
static int play_flac(int fd,const char*path){
 unsigned long bytes=0,total=0;if(available(path,&bytes,&total)!=1||bytes!=total)return 1;
 struct flac_input input={fd,0,total};drflac*f=drflac_open(flac_read,flac_seek,flac_tell,&input,NULL);
 if(!f||f->channels<1||f->channels>8||f->sampleRate<8000||f->sampleRate>192000||f->bitsPerSample>32){if(f)drflac_close(f);puts("{\"formatError\":true}");return 1;}
 unsigned rate=f->sampleRate,channels=f->channels,bits=f->bitsPerSample;bool paused=false;uint64_t samples=0,last=0;int failed=0;char command[256];size_t used=0;
 int32_t decoded[512*8],stereo[512*2];int16_t wire[3072*2];struct pcm_resampler rs={0};struct flac_filter filter;flac_filter_init(&filter,rate);
 while(!stopping){
  char c;while(read(0,&c,1)==1){
   if(c=='\n'){command[used]=0;used=0;long n;
    if(!strcmp(command,"stop")){stopping=1;break;}
    if(sscanf(command,"pause %ld",&n)==1){paused=n!=0;if(pcm)snd_pcm_drop(pcm);if(bluetooth)bt_close();}
    else if(sscanf(command,"volume %ld",&n)==1&&n>=0&&n<=120){volume=n;if(ctl)control("master volume",volume,NULL,false);}
    else if(sscanf(command,"seek %ld",&n)==1&&n>=0&&n<=86400000){uint64_t frame=(uint64_t)n*rate/1000;if(frame>f->totalPCMFrameCount)frame=f->totalPCMFrameCount;if(!drflac_seek_to_pcm_frame(f,frame)){failed=1;stopping=1;break;}samples=frame;memset(&rs,0,sizeof(rs));flac_filter_init(&filter,rate);if(pcm)snd_pcm_drop(pcm);if(bluetooth)bt_close();}
   }else if(used<sizeof(command)-1)command[used++]=c;else{failed=1;stopping=1;break;}
  }
  if(stopping)break;uint64_t t=clock_ms();
  if(t-last>=250){printf("{\"elapsed\":%llu,\"paused\":%s,\"volume\":%d,\"rate\":%u,\"sourceRate\":%u,\"sourceBits\":%u,\"sourceChannels\":%u,\"outputBits\":%u}\n",(unsigned long long)(samples*1000/rate),paused?"true":"false",volume,bluetooth?48000:rate,rate,bits,channels,bluetooth?16:32);last=t;}
  if(paused){usleep(10000);continue;}
  unsigned frames=(unsigned)drflac_read_pcm_frames_s32(f,512,decoded);if(!frames){if(samples<f->totalPCMFrameCount){failed=1;puts("{\"formatError\":true}");}break;}
  for(unsigned i=0;i<frames;i++)flac_stereo(decoded+i*channels,channels,stereo+i*2);
  if(bluetooth){
   unsigned count=0;for(unsigned i=0;i<frames;i++){if(rate>48000)flac_filter_frame(&filter,stereo+2*i);int16_t pair[12];unsigned n=pcm_resample(&rs,rate,(int16_t)(stereo[2*i]>>16),(int16_t)(stereo[2*i+1]>>16),pair);for(unsigned k=0;k<n*2;k++)wire[count++]=pair[k];}
   if(bt_fd<0&&(pan_bluetooth?pan_bt_open():bt_open(48000))<0){puts("{\"transportError\":true}");failed=1;break;}
   for(unsigned i=0;i<count/2;){unsigned n=count/2-i;if(n>512)n=512;int done=pan_bluetooth?pan_bt_write(wire+i*2,n,2,48000,volume):bt_write(wire+i*2,n,2,48000,volume);if(done<0){puts("{\"transportError\":true}");failed=1;break;}i+=done;}if(failed)break;
  }else{
   if(!pcm){if(route()<0||open_pcm_format(rate,2,SND_PCM_FORMAT_S32_LE)<0){puts("{\"formatError\":true}");failed=1;break;}}
   if(snd_pcm_state(pcm)==SND_PCM_STATE_SETUP)snd_pcm_prepare(pcm);unsigned written=0;
   while(written<frames&&!stopping){snd_pcm_sframes_t n=snd_pcm_writei(pcm,stereo+written*2,frames-written);if(n>0)written+=n;else if(n==-EAGAIN)snd_pcm_wait(pcm,20);else if(n==-EPIPE||n==-ESTRPIPE){if(snd_pcm_recover(pcm,n,1)<0){failed=1;stopping=1;}}else{failed=1;stopping=1;}}
  }
  samples+=frames;
 }
 if(pcm&&!stopping&&!failed){uint64_t deadline=clock_ms()+500;while(!stopping&&clock_ms()<deadline){int r=snd_pcm_drain(pcm);if(r!=-EAGAIN)break;usleep(10000);}}
 drflac_close(f);return failed;
}
