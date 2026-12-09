/* SPDX-License-Identifier: MIT
 * Causal linear interpolation, <=192 kHz input ->48 kHz stereo. One source
 * frame latency, persistent fractional phase across decoder block boundaries.
 * Experimental SBC path, not a lossless/high-quality resampling claim.
 */
#ifndef ZX_PCM_RESAMPLE_H
#define ZX_PCM_RESAMPLE_H
#include <stdint.h>
#include <stdbool.h>
struct pcm_resampler { int16_t previous[2]; unsigned phase; bool primed; };
/* Call per input stereo frame. Capacity must be >=6 stereo frames (8 kHz). */
static unsigned pcm_resample(struct pcm_resampler *s, unsigned rate,
                            int16_t left,int16_t right,int16_t out[12]){
 if(rate<8000||rate>192000)return 0;
 unsigned n=0;
 if(s->primed){
  while(s->phase<48000){
   out[2*n]=(int16_t)(s->previous[0]+((int64_t)left-s->previous[0])*s->phase/48000);
   out[2*n+1]=(int16_t)(s->previous[1]+((int64_t)right-s->previous[1])*s->phase/48000);
   ++n;s->phase+=rate;
  }
  s->phase-=48000;
 }
 s->previous[0]=left;s->previous[1]=right;s->primed=true;return n;
}
#endif
