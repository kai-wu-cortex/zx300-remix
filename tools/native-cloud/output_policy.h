/* SPDX-License-Identifier: MIT. Ordered hardware routing and wireless pacing. */
#ifndef ZX_OUTPUT_POLICY_H
#define ZX_OUTPUT_POLICY_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

typedef int (*output_control)(const char *,long,const char *,bool);
/* CXD3778GF: SE is none/3pin/4pin/5pin/antenna, BTL is none/btl.
 * Only a single, unambiguous headphone on the selected jack may play. */
static inline bool output_jack_ok(bool balanced,int se,int btl){
    return balanced ? se==0&&btl==1 : se>=1&&se<=3&&btl==0;
}
/* Allow late jack detection for up to 2.3 seconds before touching any
 * mixer setting. Once detected, a change must abort this start. */
static inline int output_stable_jack(int (*read_kind)(void),bool (*wait_ms)(unsigned)){
    int kind=read_kind();
    for(unsigned i=0;!kind&&i<46;i++){
        if(!wait_ms(50))return 0;
        kind=read_kind();
    }
    return kind>0&&wait_ms(20)&&read_kind()==kind?kind:0;
}
/* apply() must confirm each hardware value. Leave master volume at zero
 * until the caller has configured its PCM and checked the jack again. */
static inline int output_stage(bool balanced,bool digital,bool headphone,
                               output_control apply){
    if(apply("master volume",0,NULL,false)<0||
       apply("master gain",0,NULL,true)<0||
       apply("analog playback mute",1,NULL,false)<0||
       apply("analog input device",0,"off",false)<0||
       apply("output device",0,"headphone",false)<0||
       apply("headphone amp",0,balanced?"smaster-btl":"smaster-se",false)<0||
       apply("playback mute",0,NULL,false)<0||
       (digital&&apply("digital playback mute",0,NULL,false)<0)||
       (headphone&&apply("headphone mute",0,NULL,false)<0))return -1;
    return 0;
}
static inline int output_apply(bool balanced,int level,bool digital,bool headphone,
                               output_control apply){
    if(level<0||level>120||output_stage(balanced,digital,headphone,apply)<0)return -1;
    return apply("master volume",level,NULL,false);
}
/* Snapshot slot zero is volume. Never raise it over an uncertain route. */
static inline int output_restore(unsigned count,output_control apply,int (*undo)(unsigned)){
    if(!count||apply("master volume",0,NULL,false)<0)return -1;
    bool ok=true;
    while(count>1)if(undo(--count)<0)ok=false;
    if(!ok)return -1;
    if(undo(0)>=0)return 0;
    /* The hardware might have accepted the write before readback failed. */
    (void)apply("master volume",0,NULL,false);
    return -1;
}
/* Absorb normal scheduler jitter. A late wake cannot turn a long radio
 * stall into a burst of packets competing with the PAN download. */
static inline uint64_t pcm_schedule(uint64_t due,uint64_t t,unsigned frames,unsigned rate){
    if(!rate||!frames)return t;
    uint64_t block_us=(uint64_t)frames*1000000/rate;
    return t>due&&t-due>=block_us?t:due;
}
#endif
