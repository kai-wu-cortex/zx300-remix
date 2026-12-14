/* SPDX-License-Identifier: MIT. Sony PCM4 policy 2 candidate.
 * Caller owns the exclusive decoder lifetime and verifies firmware identity.
 * This module changes only dpidle_state's switch and mode. It is not selected
 * by the production player until the ULP route has passed device validation.
 * Include pcm_idle_restore.h first, or inject its read/inventory operations. */
#ifndef ZX_PCM4_MODE_LEASE_H
#define ZX_PCM4_MODE_LEASE_H
#include <stdbool.h>
#include <stddef.h>
#include <string.h>

static inline int pcm4_mode_read(void){
    char buf[4096];const char key[]="dpidle_mode=";
    if(!lp_idle_load("/sys/power/dpidle_state",buf,sizeof(buf)))return -1;
    const char *p=strstr(buf,key);
    if(!p||(p!=buf&&p[-1]!='\n'))return -1;
    p+=sizeof(key)-1;
    if((*p!='0'&&*p!='1')||p[1]!='\n'||strstr(p,key))return -1;
    return *p-'0';
}
#ifndef ZX_PCM4_MODE_TEST
#if defined(__linux__)
#include <fcntl.h>
#include <unistd.h>
static bool pcm4_mode_write(const char *value){
    int fd=open("/sys/power/dpidle_state",O_WRONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return false;
    size_t length=strlen(value);
    bool ok=write(fd,value,length)==(ssize_t)length;
    return close(fd)==0&&ok;
}
#else
static bool pcm4_mode_write(const char *value){(void)value;return false;}
#endif
#endif

struct pcm4_mode_lease {
    unsigned generation;
    bool active,ready,pending,failed;
};
typedef bool (*pcm4_mode_receipt)(unsigned generation);

/* A lease with no open PCM still owns a partial initialization. Keep it until
 * both controls are restored and the release receipt has been accepted. */
static inline bool pcm4_mode_matches(int mode,int idle){
    return lp_idle_all_closed()&&pcm4_mode_read()==mode&&lp_idle_read()==idle;
}
static inline bool pcm4_mode_step(int mode,int idle,const char *command,int next_mode,int next_idle){
    if(!pcm4_mode_matches(mode,idle)||!pcm4_mode_write(command))return false;
    return pcm4_mode_read()==next_mode&&lp_idle_read()==next_idle;
}
static inline bool pcm4_mode_acquire(struct pcm4_mode_lease *lease,unsigned generation,
                                    pcm4_mode_receipt announce){
    if(lease->active||!generation||!announce||!pcm4_mode_matches(0,1))return false;
    if(!announce(generation))return false;
    *lease=(struct pcm4_mode_lease){.generation=generation,.active=true,.pending=true};
    if(!pcm4_mode_step(0,1,"0\n",0,0)||!pcm4_mode_step(0,0,"mode 1\n",1,0)){
        lease->failed=true;
        return false;
    }
    /* The caller rechecks idle ports before opening the exclusive PCM4. */
    lease->ready=true;
    return true;
}
static inline void pcm4_mode_restart(struct pcm4_mode_lease *lease){lease->pending=true;}
static inline bool pcm4_mode_after_start(struct pcm4_mode_lease *lease,bool running){
    if(!lease->active||!lease->ready||lease->failed)return false;
    if(!lease->pending||!running)return true;
    if(pcm4_mode_read()!=1||lp_idle_read()!=1){lease->failed=true;return false;}
    lease->pending=false;
    return true;
}

/* Called only after closing this PCM, or after the parent has reaped its
 * exact decoder. Never manufacture a lease merely from a sysfs value.
 * When any other PCM is open, retain the lease without touching power. */
static inline bool pcm4_mode_release(struct pcm4_mode_lease *lease,pcm4_mode_receipt released){
    if(!lease->active)return true;
    lease->ready=false;
    if(!released||!lp_idle_all_closed())return false;
    int mode=pcm4_mode_read(),idle=lp_idle_read();
    if((mode!=0&&mode!=1)||(idle!=0&&idle!=1))return false;
    if(mode==1){
        /* STOP normally sets switch=0. A partial/failed STOP is quiesced
         * before returning the mode, with a fresh port inventory each time. */
        if(idle==1&&!pcm4_mode_step(1,1,"0\n",1,0))return false;
        if(!pcm4_mode_step(1,0,"mode 0\n",0,0))return false;
        idle=0;
    }
    if(idle==0&&!pcm4_mode_step(0,0,"1\n",0,1))return false;
    if(!pcm4_mode_matches(0,1)||!released(lease->generation))return false;
    *lease=(struct pcm4_mode_lease){0};
    return true;
}

/* Only for the parent's authenticated decoder-event stream. A duplicate
 * receipt is idempotent; a different outstanding generation must reconcile. */
static inline bool pcm4_mode_adopt(struct pcm4_mode_lease *lease,unsigned generation){
    if(!generation)return false;
    if(lease->active)return lease->generation==generation;
    *lease=(struct pcm4_mode_lease){.generation=generation,.active=true};
    return true;
}
static inline bool pcm4_mode_accept_release(struct pcm4_mode_lease *lease,unsigned generation){
    if(!lease->active||!generation||generation!=lease->generation)return false;
    *lease=(struct pcm4_mode_lease){0};
    return true;
}
#endif
