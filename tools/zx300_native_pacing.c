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
static pthread_once_t once=PTHREAD_ONCE_INIT;
static unsigned (*original_swap)(void *,void *);
static void resolve(void){
    void *h=dlopen("/system/lib/libMali_linux.so",RTLD_LAZY|RTLD_NOLOAD);
    if(h)original_swap=dlsym(h,"eglSwapBuffers");
    if(!original_swap)original_swap=dlsym(RTLD_NEXT,"eglSwapBuffers");
}
unsigned eglSwapBuffers(void *display,void *surface){
    static __thread uint64_t deadline;
    static __thread int announced;
    pthread_once(&once,resolve);
    if(!original_swap || original_swap==eglSwapBuffers)return 0;
    if(!announced){fprintf(stderr,"zx300 native frame pacing active\n");announced=1;}
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    uint64_t now=(uint64_t)t.tv_sec*1000000000+t.tv_nsec;
    if(deadline>now && deadline-now<16666667){
        t.tv_sec=deadline/1000000000;t.tv_nsec=deadline%1000000000;
        while(clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&t,0)==EINTR){}
        now=deadline;
    }
    /* Idle gaps and missed deadlines never generate catch-up bursts. */
    deadline=now+16666667;
    return original_swap(display,surface);
}
