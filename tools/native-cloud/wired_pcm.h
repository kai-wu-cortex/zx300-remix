/* SPDX-License-Identifier: MIT
 * Shared 3.5/4.4 mm PCM writer. Never change mixer gain during recovery.
 * All storage belongs to the decoder, not the UI or the download worker. */
#ifndef ZX_WIRED_PCM_H
#define ZX_WIRED_PCM_H
#include <stdint.h>
#include <errno.h>
struct wired_state {
    unsigned rate,channels,bytes,fade,progress,buffer_ms;
    unsigned xruns,suspends,burst;
    uint64_t since;
};
static struct wired_state wired;

static void wired_fade(void *samples,unsigned frames){
    if(wired.progress>=wired.fade)return;
    unsigned length=wired.fade-wired.progress;
    if(length>frames)length=frames;
    for(unsigned i=0;i<length;i++){
        for(unsigned c=0;c<wired.channels;c++){
            unsigned j=i*wired.channels+c;
            if(wired.bytes==2){
                int16_t *p=samples;
                p[j]=(int16_t)((int64_t)p[j]*(wired.progress+i)/wired.fade);
            }else{
                int32_t *p=samples;
                p[j]=(int32_t)((int64_t)p[j]*(wired.progress+i)/wired.fade);
            }
        }
    }
    wired.progress+=length;
}
static int wired_fault(int err){
    if(err==-EINTR)return 0;
    if(err!=-EPIPE&&err!=-ESTRPIPE)return -1;
    if(err==-EPIPE)wired.xruns++;else wired.suspends++;
    az_drops++;
    uint64_t tick=clock_ms();
    if(!wired.burst||tick-wired.since>=2000){wired.since=tick;wired.burst=0;}
    wired_report();
    /* Do not keep restarting a flapping output. The launcher retains position. */
    if(++wired.burst>3||snd_pcm_recover(pcm,err,1)<0)return -1;
    wired.progress=0;
    return 0;
}
static int wired_write(void *samples,unsigned frames){
    if(snd_pcm_state(pcm)==SND_PCM_STATE_SETUP){
        if(snd_pcm_prepare(pcm)<0)return -1;
        wired.progress=0;
    }
    unsigned sent=0;
    int apply=1;
    while(sent<frames&&!stopping){
        unsigned char *p=(unsigned char*)samples+sent*wired.bytes*wired.channels;
        /* A short write or EAGAIN must not attenuate the same block twice. */
        if(apply){wired_fade(p,frames-sent);apply=0;}
        snd_pcm_sframes_t n=snd_pcm_writei(pcm,p,frames-sent);
        if(n>0){sent+=(unsigned)n;continue;}
        if(n==-EAGAIN||n==0){
            n=snd_pcm_wait(pcm,20);
            if(n>=0||n==-EAGAIN)continue;
        }
        if(n==-EINTR)continue;
        if(wired_fault((int)n)<0)return -1;
        apply=1;
    }
    return (int)sent;
}
#endif
