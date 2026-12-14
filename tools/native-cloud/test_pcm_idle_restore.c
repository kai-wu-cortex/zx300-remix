/* SPDX-License-Identifier: MIT. No real power or sound nodes in this test. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

static const char *off="dpidle_cnt[0]=3\nsoidle_switch=0, dpidle_switch=0, slidle_switch=1, rgidle_switch=1, \n";
static const char *on="dpidle_switch=1, slidle_switch=1, \n";
static const char *current,*busy,*hidden;
static int writes,reads;
static bool rejected,ignored,changed,no_inventory;
static char *ports[]={
    "/proc/asound/card0/pcm0p/sub0","/proc/asound/card0/pcm1p/sub0",
    "/proc/asound/card0/pcm2p/sub0","/proc/asound/card0/pcm3p/sub0",
    "/proc/asound/card0/pcm4p/sub0","/proc/asound/card0/pcm5p/sub0",
    "/proc/asound/card1/pcm0p/sub1"
};
static size_t count=sizeof(ports)/sizeof(ports[0]);

static bool lp_idle_load(const char *path,char *out,size_t cap){
    const char *text;
    if(!strcmp(path,"/sys/power/idle_state")){
        if(++reads==2&&changed)current=on;
        text=current;
    }else{
        assert(!strncmp(path,"/proc/asound/",13)&&strstr(path,"/status"));
        if(hidden&&strstr(path,hidden))return false;
        text=busy&&strstr(path,busy)?"state: RUNNING\n":"closed\n";
    }
    if(!text||strlen(text)>=cap)return false;
    strcpy(out,text);
    return true;
}
static bool lp_idle_enable(void){
    writes++;
    if(rejected)return false;
    if(!ignored)current=on;
    return true;
}
static bool lp_idle_all_closed(void);
#define ZX_LP_IDLE_TEST
#include "pcm_idle_restore.h"
static bool lp_idle_all_closed(void){
    return !no_inventory&&lp_idle_check_ports(ports,count);
}
int main(void){
    const char *invalid[]={NULL,"","dpidle_state=1, ","xdpidle_switch=1, ",
        "dpidle_switch=2, ","dpidle_switch=10, ","dpidle_switch=0",
        "dpidle_switch=-1, ","dpidle_switch=1,garbage","dpidle_switch=0, dpidle_switch=1, "};
    for(size_t i=0;i<sizeof(invalid)/sizeof(invalid[0]);i++){
        current=invalid[i];
        assert(lp_idle_read()==-1&&!lp_idle_restore(1));
    }
    current=on;
    assert(lp_idle_read()==1&&lp_idle_restore(1)&&!lp_idle_restore(0));
    current=off;
    assert(lp_idle_read()==0&&lp_idle_restore(0)&&!lp_idle_restore(-1)&&!lp_idle_restore(2));
    no_inventory=true;assert(!lp_idle_restore(1));no_inventory=false;
    count=5;assert(!lp_idle_restore(1));count=7;
    for(size_t i=0;i<count;i++){
        busy=ports[i];assert(!lp_idle_restore(1));busy=NULL;
        hidden=ports[i];assert(!lp_idle_restore(1));hidden=NULL;
    }
    changed=true;reads=0;assert(lp_idle_restore(1)&&current==on);changed=false;
    assert(!writes);
    current=off;rejected=true;assert(!lp_idle_restore(1)&&writes==1);rejected=false;
    ignored=true;assert(!lp_idle_restore(1)&&writes==2);ignored=false;
    assert(lp_idle_restore(1)&&writes==3&&current==on);
    assert(lp_idle_restore(1)&&writes==3);
    puts("PCM4 idle restore: ownership, full playback inventory, races and readback passed");
    return 0;
}
