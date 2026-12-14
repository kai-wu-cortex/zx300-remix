/* SPDX-License-Identifier: MIT. PCM4 START enables deep idle in the ZX300
 * kernel. Reapply the measured playback restriction after each real START.
 * The PCM owner restores its previous setting only after closing playback. */
#ifndef ZX_PCM4_IDLE_GUARD_H
#define ZX_PCM4_IDLE_GUARD_H
#include <stdbool.h>

#ifndef ZX_PCM4_GUARD_TEST
static bool pcm4_idle_disable(void){
    int fd=open("/sys/power/dpidle_state",O_WRONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return false;
    bool ok=write(fd,"0\n",2)==2;
    return close(fd)==0&&ok;
}
#endif

struct pcm4_idle_guard {bool pending,failed;};
static inline void pcm4_guard_begin(struct pcm4_idle_guard *g){
    *g=(struct pcm4_idle_guard){.pending=true};
}
static inline void pcm4_guard_restart(struct pcm4_idle_guard *g){g->pending=true;}
static inline bool pcm4_guard_after(struct pcm4_idle_guard *g,bool running){
    if(g->failed)return false;
    if(!g->pending||!running)return true;
    int current=lp_idle_read();
    if(current==0){g->pending=false;return true;}
    if(current==1&&pcm4_idle_disable()&&lp_idle_read()==0){
        g->pending=false;return true;
    }
    g->failed=true;
    return false;
}
#endif
