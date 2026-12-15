/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdio.h>
#include "audio_ring.h"
#include "../native-cloud/pcm_resample.h"
int main(void){
 /* 88-byte SBC at bitpool 38. Do not change the encoder to fit the radio. */
 assert(audio_sbc_batch(1024,679,88)==7);
 assert(audio_sbc_batch(1024,720,88)==7);
 assert(audio_sbc_batch(1024,721,88)==8);
 assert(audio_sbc_batch(1024,1021,88)==8);
 assert(audio_sbc_batch(529,679,88)==6);
 assert(audio_sbc_batch(1024,369,88)==8);
 assert(audio_sbc_batch(1024,0,88)==8);
 assert(!audio_sbc_batch(88,679,88));
 assert(!audio_sbc_batch(-1,679,88));
 assert(!audio_sbc_batch(1024,679,0));
 struct audio_ring r={0};unsigned char data[4096],out[4096];
 for(unsigned j=0;j<10000;j++){
  size_t n=1+(j*71)%sizeof(data);memset(data,j,n);
  assert(audio_ring_write(&r,data,n)==n);assert(audio_ring_read(&r,out,n)==n);assert(!memcmp(data,out,n));
 }
 for(unsigned i=0;i<16;i++)assert(audio_ring_write(&r,data,sizeof(data))==sizeof(data));
 assert(!audio_ring_write(&r,data,1));assert(r.used==AUDIO_RING_BYTES);
 for(unsigned i=0;i<16;i++)assert(audio_ring_read(&r,out,sizeof(out))==sizeof(out));
 assert(!audio_ring_read(&r,out,1));
 unsigned rates[]={8000,11025,16000,22050,32000,44100,48000};
 for(unsigned k=0;k<sizeof(rates)/sizeof(*rates);k++){
  struct pcm_resampler s={0};unsigned count=0,rate=rates[k];
  for(unsigned i=0;i<=rate;i++){
   int16_t pcm[12];unsigned n=pcm_resample(&s,rate,12345,-12345,pcm);assert(n<=6);
   for(unsigned j=0;j<n;j++){assert(pcm[j*2]==12345);assert(pcm[j*2+1]==-12345);}count+=n;
  }
  assert(count==48000);
 }
 /* 48 kHz is bit exact with a single sample of latency. */
 struct pcm_resampler s={0};int16_t pcm[12];
 assert(!pcm_resample(&s,48000,-32768,32767,pcm));
 assert(pcm_resample(&s,48000,32767,-32768,pcm)==1);assert(pcm[0]==-32768&&pcm[1]==32767);
 puts("ring wrap/backpressure and resampler rate/stereo/bounds: PASS");return 0;
}
