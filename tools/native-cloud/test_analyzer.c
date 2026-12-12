/* SPDX-License-Identifier: MIT */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include "analyzer_dsp.h"
static struct az_meter m;
static void sine(unsigned hz,int sign){
    az_init(&m,hz);
    for(unsigned i=0;i<hz;i++){
        float v=.5f*(float)sin(2*AZ_PI*1000*i/hz);
        az_push(&m,v,v*sign,2);
    }
    az_snapshot(&m);
    int max=0;for(int i=1;i<AZ_BANDS;i++)if(m.bands[0][i]>m.bands[0][max])max=i;
    printf("%u Hz: band %d, %.2f LUFS, %.2f dBTP, corr %.2f, width %.2f\n",hz,max,m.lufs,m.dbtp,m.corr,m.width);
    assert(abs(max-36)<=2&&fabs(m.lufs+6.02)<.23&&fabs(m.dbtp+6.02)<.1);
    assert(fabs(m.corr-sign)<.0001&&fabs(m.width-(sign>0?0:100))<.05);
}
int main(void){
    sine(44100,1);sine(48000,-1);sine(96000,1);sine(192000,-1);
    az_init(&m,48000);
    for(int i=0;i<48000;i++)az_push(&m,0,0,2);
    az_snapshot(&m);assert(!m.valid&&m.key<0&&!m.bpm&&m.dbtp< -100);
    for(int i=0;i<48000*8;i++)az_push(&m,i%24000<480?.25f:0,0,2);
    az_snapshot(&m);printf("tempo %d\n",m.bpm);assert(m.bpm==120);
    az_init(&m,48000);
    for(int i=0;i<48000*4;i++){
        double t=i*2*AZ_PI/48000;
        float v=.2f*(float)(sin(t*261.63)+sin(t*329.63)+sin(t*392));
        az_push(&m,v,v,2);
        if(i%6000==5999)az_snapshot(&m);
    }
    printf("key %d\n",m.key);assert(m.key==0);
    az_init(&m,48000);assert(!m.filled&&!m.ticks&&!m.valid);
    return 0;
}
