/* SPDX-License-Identifier: MIT. Opt-in bounded diagnostics, no media/user data. */
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#define ZX_TRACE_CAP 4096
struct zx_frame_sample {uint64_t enter,ready,leave,cpu_enter,cpu_leave;};
struct zx_frame_trace {uint32_t magic,capacity,count,enabled,period_ns,reserved;struct zx_frame_sample samples[ZX_TRACE_CAP];};
static struct zx_frame_trace *zx_trace;
static uint64_t zx_clock(clockid_t kind){struct timespec t;clock_gettime(kind,&t);return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
static void zx_profile_init(void){
 if(access("/system/vendor/sony/bin/ZX300NativeUI.profile",F_OK))return;
 int fd=open("/tmp/zx300-native-frame-profile",O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
 if(fd<0)return;
 if(ftruncate(fd,sizeof(struct zx_frame_trace))){close(fd);return;}
 void*p=mmap(NULL,sizeof(struct zx_frame_trace),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);close(fd);
 if(p==MAP_FAILED)return;
 zx_trace=p;zx_trace->magic=0x5a583334;zx_trace->capacity=ZX_TRACE_CAP;zx_trace->period_ns=16666667;zx_trace->enabled=1;
}
static uint64_t zx_profile_period(void){
 if(!zx_trace)return 16666667;
 uint32_t n=*(volatile uint32_t*)&zx_trace->period_ns;
 return n==0 || (n>=10000000&&n<=20000000)?n:16666667;
}
static void zx_profile_record(struct zx_frame_sample *s){
 if(!zx_trace || !zx_trace->enabled)return;
 uint32_t n=zx_trace->count;zx_trace->samples[n%ZX_TRACE_CAP]=*s;
 __sync_synchronize();zx_trace->count=n+1;
}
