/* SPDX-License-Identifier: MIT. Link the unmodified C reference and production
 * Rust implementation in the same process. Inputs are synthetic. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include "../analyzer_dsp.h"
#include "policy.h"
#ifdef ZX300_RUST_LITE
#error "Build the reference without the Rust dispatcher"
#endif

static struct az_meter meter;
static uint32_t seed=104729;
static uint32_t next_value(void){
    seed=1664525u*seed+1013904223u;
    return seed;
}

static void sample(unsigned kind,unsigned period){
    for(unsigned j=0;j<AZ_TICKS;j++){
        float noise=(float)(next_value()>>8)/16777216.0f;
        unsigned phase=j%period;
        meter.onset[j]=kind==0?0:kind==1?noise:kind==2?noise*0.00005f:
                       kind==3?(phase==0?1.0f:0):kind==4?noise*noise*noise:
                       (phase<2?0.75f:noise*0.1f);
    }
}
static int rust_bpm(void){return zx_rust_tempo(meter.onset,AZ_TICKS,meter.ticks);}
static volatile int sink;
static double measure(unsigned repeat,int rust){
    clock_t start=clock();
    for(unsigned i=0;i<repeat;i++){
        meter.ticks=AZ_TICKS+i;
        sink+=rust?rust_bpm():az_tempo(&meter);
    }
    return 1000.0*(clock()-start)/CLOCKS_PER_SEC;
}
int main(int argc,char **argv){
    const unsigned boundary[]={0,399,400,401,799,800,801,1599,1600,1601,UINT32_MAX};
    unsigned checked=0;
    for(unsigned i=0;i<600;i++){
        sample(i%6,30+next_value()%71);
        meter.ticks=i<66?boundary[i/6]:400+next_value()%50000;
        int expected=az_tempo(&meter);
        int actual=rust_bpm();
        if(expected!=actual){
            fprintf(stderr,"mismatch #%u ticks=%u C=%d Rust=%d\n",i,meter.ticks,expected,actual);
            return 1;
        }
        checked++;
    }
    printf("TEMPO_PARITY_OK %u\n",checked);
    if(argc==2 && !strcmp(argv[1],"--bench")){
        sample(5,47);
        for(unsigned run=0;run<5;run++){
            double times[2];
            for(int i=0;i<2;i++){
                int which=(i+(int)run)%2;
                times[which]=measure(2000,which);
            }
            printf("BPM 2000 snapshots C=%.2f ms Rust=%.2f ms\n",times[0],times[1]);
        }
    }
    return 0;
}
