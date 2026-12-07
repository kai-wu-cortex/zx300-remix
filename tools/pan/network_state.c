/* SPDX-License-Identifier: MIT
 * Private persistent entropy seed and RTC lifecycle for Sony Linux 3.10.
 * No network time or certificate verification bypass.
 */
#define _GNU_SOURCE
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/ioctl.h>
#include <linux/rtc.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#define STATE "/data/rockbox-zx300/network"
#define RUN "/tmp/zx300-pan-r22"
#define FLOOR 1767225600L
static void wipe(void *data,size_t size){volatile unsigned char *p=data;while(size--)*p++=0;}
static int all(int fd,void *buf,size_t size,int writing) {
    unsigned char *p=buf;
    while(size) { ssize_t n=writing?write(fd,p,size):read(fd,p,size);if(n<=0)return -1;p+=n;size-=n; }return 0;
}
static int atomic_save(const char *name,void *data,size_t size) {
    char path[256],tmp[256];snprintf(path,sizeof(path),STATE "/%s",name);snprintf(tmp,sizeof(tmp),STATE "/%s.new",name);
    int fd=open(tmp,O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600);if(fd<0)return -1;
    int r=all(fd,data,size,1);if(fsync(fd))r=-1;if(close(fd))r=-1;
    if(r||rename(tmp,path))return -1;
    fd=open(STATE,O_RDONLY|O_DIRECTORY);if(fd<0)return -1;r=fsync(fd);close(fd);return r;
}
static int clock_checkpoint(void) {
    time_t now=time(NULL);if(now<FLOOR)return -1;
    char buf[32];int len=snprintf(buf,sizeof(buf),"%lld\n",(long long)now);
    if(atomic_save("last-time",buf,len))return -1;
    int fd=open("/dev/rtc0",O_RDWR);if(fd<0)return -1;
    struct tm t;gmtime_r(&now,&t);
    struct rtc_time rt={.tm_sec=t.tm_sec,.tm_min=t.tm_min,.tm_hour=t.tm_hour,.tm_mday=t.tm_mday,
       .tm_mon=t.tm_mon,.tm_year=t.tm_year,.tm_wday=t.tm_wday,.tm_yday=t.tm_yday,.tm_isdst=0};
    int r=ioctl(fd,RTC_SET_TIME,&rt);close(fd);return r;
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    umask(077);mkdir(STATE,0700);mkdir(RUN,0700);
    if(!strcmp(argv[1],"checkpoint")) {int r=clock_checkpoint();printf("rtc_checkpoint=%s\n",r?"failed":"ok");return r?1:0;}
    if(strcmp(argv[1],"init"))return 2;
    if(!access(RUN "/entropy-ready",F_OK)&&time(NULL)>=FLOOR){puts("state_ready");return 0;}
    /* Avoid reseeding on every search; marker is on tmpfs and cannot survive boot. */
    if(access(RUN "/entropy-ready",F_OK)) {
        unsigned char seed[64],next[64];
        int fd=open(STATE "/random-seed",O_RDONLY|O_NOFOLLOW);
        struct stat st;
        if(fd<0||fstat(fd,&st)||st.st_size!=64||(st.st_mode&077)||all(fd,seed,sizeof(seed),0)) {
            if(fd>=0)close(fd);
            fputs("seed_unavailable\n",stderr);return 3;
        }
        close(fd);fd=open("/dev/urandom",O_RDWR);if(fd<0)return 3;
        int r=all(fd,seed,sizeof(seed),1)||all(fd,next,sizeof(next),0);close(fd);
        wipe(seed,sizeof(seed));
        if(r||atomic_save("random-seed",next,sizeof(next))){wipe(next,sizeof(next));return 3;}
        wipe(next,sizeof(next));
        fd=open(RUN "/entropy-ready",O_CREAT|O_WRONLY,0600);if(fd<0)return 3;close(fd);
    }
    time_t now=time(NULL),rtc=0,last=0;
    int fd=open("/dev/rtc0",O_RDONLY);struct rtc_time rt;
    if(fd>=0){if(!ioctl(fd,RTC_RD_TIME,&rt)){struct tm t={.tm_sec=rt.tm_sec,.tm_min=rt.tm_min,.tm_hour=rt.tm_hour,
        .tm_mday=rt.tm_mday,.tm_mon=rt.tm_mon,.tm_year=rt.tm_year};rtc=timegm(&t);}close(fd);}
    char buf[32]={0};fd=open(STATE "/last-time",O_RDONLY|O_NOFOLLOW);
    if(fd>=0){ssize_t n=read(fd,buf,sizeof(buf)-1);close(fd);if(n>0)last=(time_t)strtoll(buf,NULL,10);}
    time_t best=now;if(rtc>best&&rtc<2145916800L)best=rtc;if(last>best&&last<2145916800L)best=last;
    if(best<FLOOR){fputs("clock_unavailable\n",stderr);return 4;}
    if(best>now){struct timeval tv={best,0};if(settimeofday(&tv,NULL))return 4;}
    if(clock_checkpoint()) {fputs("rtc_checkpoint_failed\n",stderr);return 4;}
    puts("state_ready");return 0;
}
