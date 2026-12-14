/* SPDX-License-Identifier: MIT. Exercise candidate power policy without I/O. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
static int mode,idle,writes,mode_reads,idle_reads,inventories;
static int reject_write,partial_write,ignore_write,busy_at;
static bool all_closed,announce_ok,release_ok;
static unsigned announced,released_generation;
static const char *invalid_mode;
static char sequence[128];static size_t length;
static void event(char c){assert(length+1<sizeof(sequence));sequence[length++]=c;sequence[length]=0;}
static bool lp_idle_load(const char *path,char *out,size_t size){
    assert(!strcmp(path,"/sys/power/dpidle_state"));mode_reads++;
    int n=invalid_mode?snprintf(out,size,"%s",invalid_mode):snprintf(out,size,"dpidle_mode=%d\n",mode);
    return n>0&&(size_t)n<size;
}
static int lp_idle_read(void){idle_reads++;return idle;}
static bool lp_idle_all_closed(void){
    inventories++;
    if(busy_at&&inventories==busy_at)all_closed=false;
    return all_closed;
}
static bool pcm4_mode_write(const char *s){
    assert(all_closed);writes++;
    char op;
    if(!strcmp(s,"0\n"))op='0';
    else if(!strcmp(s,"1\n"))op='1';
    else if(!strcmp(s,"mode 1\n"))op='M';
    else if(!strcmp(s,"mode 0\n"))op='N';
    else{assert(!"unexpected power write");return false;}
    event(op);
    if(writes==reject_write)return false;
    if(writes!=ignore_write){
        if(op=='0'||op=='1')idle=op-'0';else mode=op=='M';
    }
    return writes!=partial_write;
}
#define ZX_PCM4_MODE_TEST
#include "pcm4_mode_lease.h"
static bool announce(unsigned generation){announced=generation;event('A');return announce_ok;}
static bool release_receipt(unsigned generation){
    assert(mode==0&&idle==1&&all_closed);released_generation=generation;event('R');return release_ok;
}
static void reset(void){
    mode=0;idle=1;writes=mode_reads=idle_reads=inventories=0;
    reject_write=partial_write=ignore_write=busy_at=0;
    all_closed=announce_ok=release_ok=true;
    announced=released_generation=0;invalid_mode=NULL;length=0;sequence[0]=0;
}
static void finish(struct pcm4_mode_lease *lease){
    reject_write=partial_write=ignore_write=busy_at=0;all_closed=true;invalid_mode=NULL;
    assert(pcm4_mode_release(lease,release_receipt));
    assert(!lease->active&&!lease->generation&&mode==0&&idle==1);
}
int main(void){
    struct pcm4_mode_lease lease={0};
    const char *bad[]={"", "xdpidle_mode=0\n", "dpidle_mode=2\n", "dpidle_mode=10\n",
        "dpidle_mode=-1\n", "dpidle_mode=0", "dpidle_mode=0\ndpidle_mode=1\n",
        "dpidle_mode=1garbage\n"};
    for(size_t i=0;i<sizeof(bad)/sizeof(bad[0]);i++){
        reset();invalid_mode=bad[i];
        assert(pcm4_mode_read()==-1&&!pcm4_mode_acquire(&lease,1,announce)&&!writes&&!announced);
    }
    reset();all_closed=false;assert(!pcm4_mode_acquire(&lease,1,announce)&&!writes&&!announced);
    reset();mode=1;assert(!pcm4_mode_acquire(&lease,1,announce)&&!writes&&!announced);
    reset();idle=0;assert(!pcm4_mode_acquire(&lease,1,announce)&&!writes&&!announced);
    reset();assert(!pcm4_mode_acquire(&lease,0,announce)&&!writes&&!announced);
    assert(!pcm4_mode_acquire(&lease,1,NULL)&&!writes&&!announced);
    announce_ok=false;assert(!pcm4_mode_acquire(&lease,1,announce)&&!writes&&!lease.active);
    reset();busy_at=2;
    assert(!pcm4_mode_acquire(&lease,1,announce)&&!writes&&lease.active&&lease.failed);
    finish(&lease);
    /* Reject, short/partial write and ignored write at either initialization step. */
    for(int kind=0;kind<3;kind++)for(int step=1;step<=2;step++){
        reset();
        if(kind==0)reject_write=step;else if(kind==1)partial_write=step;else ignore_write=step;
        assert(!pcm4_mode_acquire(&lease,9,announce)&&lease.active&&lease.failed&&!lease.ready);
        assert(announced==9&&sequence[0]=='A');
        finish(&lease);assert(released_generation==9);
    }
    reset();assert(pcm4_mode_acquire(&lease,10,announce));
    assert(!strcmp(sequence,"A0M")&&mode==1&&idle==0&&lease.ready);
    assert(!pcm4_mode_acquire(&lease,11,announce));
    assert(pcm4_mode_after_start(&lease,false));
    idle=1;all_closed=false; /* The kernel START enables deep idle. */
    assert(pcm4_mode_after_start(&lease,true)&&!lease.pending&&writes==2);
    int reads=mode_reads+idle_reads;
    for(int i=0;i<1000;i++)assert(pcm4_mode_after_start(&lease,true));
    assert(mode_reads+idle_reads==reads&&writes==2);
    pcm4_mode_restart(&lease);assert(pcm4_mode_after_start(&lease,true)&&writes==2);
    assert(!pcm4_mode_release(&lease,release_receipt)&&writes==2&&lease.active);
    idle=0;all_closed=true; /* STOP closes the PCM, leaving switch off. */
    finish(&lease);
    assert(!strcmp(sequence,"A0MN1R"));
    assert(pcm4_mode_release(&lease,release_receipt)&&!pcm4_mode_after_start(&lease,true));
    /* Failed START confirmation is sticky, but never prevents cleanup. */
    reset();assert(pcm4_mode_acquire(&lease,12,announce));
    assert(!pcm4_mode_after_start(&lease,true)&&lease.failed);
    idle=1;pcm4_mode_restart(&lease);assert(!pcm4_mode_after_start(&lease,true));
    finish(&lease);assert(!strcmp(sequence,"A0M0N1R"));
    /* Parent receives the lease before any mutation or before PCM-open. */
    for(int m=0;m<2;m++)for(int s=0;s<2;s++){
        reset();mode=m;idle=s;
        assert(pcm4_mode_adopt(&lease,20)&&pcm4_mode_adopt(&lease,20));
        assert(!pcm4_mode_adopt(&lease,21)&&!pcm4_mode_adopt(&lease,0));
        finish(&lease);assert(released_generation==20);
    }
    /* Failed restoration retains ownership for reconciliation. */
    for(int kind=0;kind<3;kind++)for(int step=1;step<=2;step++){
        reset();mode=1;idle=0;assert(pcm4_mode_adopt(&lease,30));
        if(kind==0)reject_write=step;else if(kind==1)partial_write=step;else ignore_write=step;
        assert(!pcm4_mode_release(&lease,release_receipt)&&lease.active&&!released_generation);
        finish(&lease);
    }
    reset();mode=1;idle=0;assert(pcm4_mode_adopt(&lease,40));busy_at=2;
    assert(!pcm4_mode_release(&lease,release_receipt)&&!writes&&lease.active);
    finish(&lease);
    reset();assert(pcm4_mode_adopt(&lease,41));mode=2;
    assert(!pcm4_mode_release(&lease,release_receipt)&&!writes&&lease.active);
    mode=0;release_ok=false;
    assert(!pcm4_mode_release(&lease,release_receipt)&&lease.active&&mode==0&&idle==1);
    release_ok=true;finish(&lease);
    puts("PCM4 mode lease: baseline, ordered writes, partial failures, running, reaping and reconciliation passed");
}
