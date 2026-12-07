/* SPDX-License-Identifier: MIT
 * Pace native Qt submissions on fbdev Mali, whose swap is asynchronous.
 * Only loaded by the Sony UI wrapper; audio and AstraPod are unaffected. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include "native_frame_profile.h"
static pthread_once_t once=PTHREAD_ONCE_INIT;
static unsigned (*original_swap)(void *,void *);
static void resolve(void){
    void *h=dlopen("/system/lib/libMali_linux.so",RTLD_LAZY|RTLD_NOLOAD);
    if(h)original_swap=dlsym(h,"eglSwapBuffers");
    if(!original_swap)original_swap=dlsym(RTLD_NEXT,"eglSwapBuffers");
    zx_profile_init();
}
unsigned eglSwapBuffers(void *display,void *surface){
    static __thread uint64_t deadline;
    static __thread int announced;
    static __thread uint64_t last_period;
    pthread_once(&once,resolve);
    if(!original_swap || original_swap==eglSwapBuffers)return 0;
    if(!announced){fprintf(stderr,"zx300 native frame pacing active\n");announced=1;}
    struct zx_frame_sample sample={0};
    if(zx_trace){sample.enter=zx_clock(CLOCK_MONOTONIC);sample.cpu_enter=zx_clock(CLOCK_THREAD_CPUTIME_ID);}
    uint64_t period=zx_profile_period();
    if(period!=last_period){deadline=0;last_period=period;}
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    uint64_t now=(uint64_t)t.tv_sec*1000000000+t.tv_nsec;
    if(deadline>now && deadline-now<period){
        t.tv_sec=deadline/1000000000;t.tv_nsec=deadline%1000000000;
        while(clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&t,0)==EINTR){}
        now=deadline;
    }
    /* Idle gaps and missed deadlines never generate catch-up bursts. */
    deadline=now+period;
    if(zx_trace)sample.ready=zx_clock(CLOCK_MONOTONIC);
    unsigned result=original_swap(display,surface);
    if(zx_trace){sample.leave=zx_clock(CLOCK_MONOTONIC);sample.cpu_leave=zx_clock(CLOCK_THREAD_CPUTIME_ID);zx_profile_record(&sample);}
    return result;
}
