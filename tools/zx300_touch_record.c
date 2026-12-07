/* SPDX-License-Identifier: GPL-2.0-or-later
 * Read-only, bounded evdev capture; flush each line even without a terminal. */
#include <linux/input.h>
#include <fcntl.h>
#include <unistd.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <time.h>

static uint64_t milliseconds(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}

int main(int argc,char **argv)
{
    int seconds=argc==2 ? atoi(argv[1]) : 60;
    if(seconds<1 || seconds>180) return 2;
    int fd=open("/dev/input/event1",O_RDONLY|O_NONBLOCK);
    if(fd<0) {perror("event1");return 1;}
    setvbuf(stdout,NULL,_IOLBF,0);
    uint64_t until=milliseconds()+seconds*1000;
    struct pollfd p={fd,POLLIN,0};
    unsigned count=0;
    printf("capture_started seconds=%d\n",seconds);
    while(milliseconds()<until) {
        if(poll(&p,1,100)<=0) continue;
        struct input_event e;
        while(read(fd,&e,sizeof(e))==sizeof(e)) {
            printf("%ld.%06ld %u %u %d\n",(long)e.time.tv_sec,
                   (long)e.time.tv_usec,e.type,e.code,e.value);
            count++;
        }
    }
    printf("capture_finished events=%u\n",count);
    close(fd);
    return 0;
}
