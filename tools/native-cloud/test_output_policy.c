/* SPDX-License-Identifier: MIT. Validate route sequencing without audio devices. */
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "output_policy.h"
static int calls,fail_at,restores,restore_fault,last_volume;
static const char *amp;
static int apply(const char *name,long value,const char *item,bool maximum){
    (void)maximum;
    calls++;
    if(calls==fail_at)return -1;
    if(!strcmp(name,"master volume"))last_volume=(int)value;
    else assert(!last_volume);
    if(!strcmp(name,"headphone amp"))amp=item;
    return 0;
}
static int undo(unsigned row){
    if(row==0)last_volume=31;
    restores++;
    return (int)row==restore_fault?-1:0;
}
int main(void){
    for(int balanced=0;balanced<=1;balanced++){
        for(int fail=0;fail<=10;fail++){
            calls=0;fail_at=fail;last_volume=0;amp=NULL;
            int rc=output_apply(balanced,24,true,true,apply);
            if(fail){assert(rc<0&&calls==fail&&!last_volume);}
            else assert(rc==0&&calls==10&&last_volume==24&&amp&&
                        !strcmp(amp,balanced?"smaster-btl":"smaster-se"));
        }
    }
    calls=0;fail_at=0;
    assert(output_apply(true,121,false,false,apply)<0&&!calls);
    assert(output_apply(true,12,false,false,apply)==0&&calls==8);
    for(restore_fault=-1;restore_fault<9;restore_fault++){
        restores=0;last_volume=0;
        int rc=output_restore(9,apply,undo);
        if(restore_fault==-1){assert(!rc&&last_volume==31&&restores==9);}
        else assert(rc<0&&!last_volume&&restores>=8);
    }
    assert(pcm_schedule(0,1000000,512,48000)==1000000);
    assert(pcm_schedule(1000000,1000400,512,48000)==1000000);
    assert(pcm_schedule(1000000,1080000,512,48000)==1080000);
    assert(pcm_schedule(1000000,1080000,1152,44100)==1080000);
    assert(pcm_schedule(1000000,999000,512,48000)==1000000);
    puts("PASS: wired amp selection, 20 route failures, restore faults and Bluetooth clock stalls");
    return 0;
}
