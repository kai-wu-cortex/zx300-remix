/* SPDX-License-Identifier: MIT. No real power nodes or audio devices. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
static int current,reads,writes;
static bool rejected,ignored;
static int lp_idle_read(void){reads++;return current;}
static bool pcm4_idle_disable(void){
    writes++;
    if(rejected)return false;
    if(!ignored)current=0;
    return true;
}
#define ZX_PCM4_GUARD_TEST
#include "pcm4_idle_guard.h"
int main(void){
    struct pcm4_idle_guard g;
    pcm4_guard_begin(&g);current=1;
    for(int i=0;i<20;i++)assert(pcm4_guard_after(&g,false));
    assert(!reads&&!writes&&g.pending);
    assert(pcm4_guard_after(&g,true)&&reads==2&&writes==1&&current==0);
    for(int i=0;i<1000;i++)assert(pcm4_guard_after(&g,true));
    assert(reads==2&&writes==1&&!g.pending);
    /* Every driver START overwrites the previous off value. */
    for(int i=0;i<4;i++){
        pcm4_guard_restart(&g);current=1;
        assert(pcm4_guard_after(&g,true)&&current==0);
    }
    assert(reads==10&&writes==5);
    pcm4_guard_begin(&g);current=0;
    assert(pcm4_guard_after(&g,true)&&reads==11&&writes==5);
    pcm4_guard_begin(&g);current=-1;
    assert(!pcm4_guard_after(&g,true)&&g.failed&&writes==5);
    current=1;pcm4_guard_restart(&g);
    assert(!pcm4_guard_after(&g,true)&&writes==5);
    pcm4_guard_begin(&g);rejected=true;
    assert(!pcm4_guard_after(&g,true)&&g.failed&&writes==6);
    pcm4_guard_begin(&g);rejected=false;ignored=true;
    assert(!pcm4_guard_after(&g,true)&&g.failed&&current==1&&writes==7);
    pcm4_guard_begin(&g);ignored=false;
    assert(pcm4_guard_after(&g,true)&&current==0&&writes==8);
    puts("PCM4 guard: start, restart, readback, failures and bounded I/O passed");
}
