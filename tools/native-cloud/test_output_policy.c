/* SPDX-License-Identifier: MIT. Validate route sequencing without audio devices. */
#include <assert.h>
#include <limits.h>
#include <string.h>
#include <stdio.h>
#include "output_policy.h"
static int calls,fail_at,restores,restore_fault,last_volume,volume_writes;
static const char *amp;
static int apply(const char *name,long value,const char *item,bool maximum){
    (void)maximum;
    calls++;
    if(calls==fail_at)return -1;
    if(!strcmp(name,"master volume")){last_volume=(int)value;volume_writes++;}
    else assert(!last_volume);
    if(!strcmp(name,"headphone amp"))amp=item;
    return 0;
}
static int undo(unsigned row){
    if(row==0)last_volume=31;
    restores++;
    return (int)row==restore_fault?-1:0;
}
static void test_jack(void){
    const int values[]={INT_MIN,-1,0,1,2,3,4,5,INT_MAX};
    for(size_t i=0;i<sizeof(values)/sizeof(values[0]);i++){
        for(size_t j=0;j<sizeof(values)/sizeof(values[0]);j++){
            int se=values[i],btl=values[j];
            assert(output_jack_ok(false,se,btl)==
                   ((se==1||se==2||se==3)&&btl==0));
            assert(output_jack_ok(true,se,btl)==(se==0&&btl==1));
        }
    }
}
static int samples[48],reads,abort_after;
static int sample_jack(void){
    assert(reads<48);
    return samples[reads++];
}
static bool wait_jack(unsigned ms){
    assert(ms==(samples[reads-1]?20u:50u));
    return reads!=abort_after;
}
static void test_jack_stability(void){
    /* An absent or unsupported socket can never prime the mixer. */
    memset(samples,0,sizeof(samples));reads=abort_after=0;
    assert(!output_stable_jack(sample_jack,wait_jack)&&reads==47);
    /* A Type Z jack may take two seconds to settle after waking. */
    samples[40]=samples[41]=3;reads=0;
    assert(output_stable_jack(sample_jack,wait_jack)==3&&reads==42);
    /* No settling into a different socket after a positive sample. */
    samples[0]=1;samples[1]=2;reads=0;
    assert(!output_stable_jack(sample_jack,wait_jack)&&reads==2);
    samples[1]=0;reads=0;
    assert(!output_stable_jack(sample_jack,wait_jack)&&reads==2);
    samples[1]=1;reads=0;abort_after=1;
    assert(!output_stable_jack(sample_jack,wait_jack)&&reads==1);
    reads=0;samples[0]=0;
    assert(!output_stable_jack(sample_jack,wait_jack)&&reads==1);
}
static void test_stage(bool balanced){
    for(int digital=0;digital<=1;digital++){
        for(int headphone=0;headphone<=1;headphone++){
            int steps=7+digital+headphone;
            for(int fail=0;fail<=steps;fail++){
                calls=volume_writes=0;fail_at=fail;last_volume=31;amp=NULL;
                int rc=output_stage(balanced,digital,headphone,apply);
                assert(calls==(fail?fail:steps));
                /* If step one failed the route must not change at all. */
                assert(last_volume==(fail==1?31:0));
                assert(volume_writes==(fail==1?0:1));
                if(fail)assert(rc<0);
                else assert(rc==0&&amp&&!strcmp(amp,balanced?"smaster-btl":"smaster-se"));
            }
        }
    }
}
int main(void){
    test_jack();
    test_jack_stability();
    for(int balanced=0;balanced<=1;balanced++){
        test_stage(balanced);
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
    assert(output_apply(false,-1,true,true,apply)<0&&!calls);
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
    puts("PASS: exclusive jack detection, muted staging, wired routes, restore and Bluetooth clock stalls");
    return 0;
}
