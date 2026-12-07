/* SPDX-License-Identifier: MIT. Bounded main-thread userspace PC sampling. */
#define _GNU_SOURCE
#include <linux/perf_event.h>
#include <sys/syscall.h>
#include <sys/mman.h>
#include <sys/ioctl.h>
#include <stdint.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
int main(int argc,char**argv){
 if(argc!=3)return 2;
 int pid=atoi(argv[1]),seconds=atoi(argv[2]);if(pid<2||seconds<1||seconds>15)return 2;
 struct perf_event_attr attr;memset(&attr,0,sizeof(attr));attr.type=PERF_TYPE_SOFTWARE;attr.size=sizeof(attr);attr.config=PERF_COUNT_SW_CPU_CLOCK;attr.sample_period=2000000;attr.sample_type=PERF_SAMPLE_IP|PERF_SAMPLE_TIME;attr.disabled=1;attr.exclude_kernel=1;attr.exclude_hv=1;
 int fd=syscall(__NR_perf_event_open,&attr,pid,-1,-1,0);if(fd<0){perror("perf_event_open");return 2;}
 size_t ps=sysconf(_SC_PAGESIZE),size=ps*17;void*m=mmap(0,size,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);if(m==MAP_FAILED){perror("mmap");close(fd);return 2;}
 struct perf_event_mmap_page*h=m;unsigned char*data=(unsigned char*)m+ps;uint64_t ips[8192],times[8192];unsigned n=0,lost=0;
 ioctl(fd,PERF_EVENT_IOC_ENABLE,0);
 for(int tick=0;tick<seconds*100;tick++){
  usleep(10000);uint64_t head=h->data_head;__sync_synchronize();uint64_t tail=h->data_tail;
  while(tail<head){struct perf_event_header eh;unsigned char rec[32];for(unsigned i=0;i<8;i++)rec[i]=data[(tail+i)%(ps*16)];memcpy(&eh,rec,8);
   if(eh.size<8||eh.size>ps*16){lost++;tail=head;break;}
   if(eh.type==PERF_RECORD_SAMPLE&&eh.size>=24&&n<8192){for(unsigned i=0;i<8;i++)rec[i]=data[(tail+8+i)%(ps*16)];memcpy(&ips[n],rec,8);for(unsigned i=0;i<8;i++)rec[i]=data[(tail+16+i)%(ps*16)];memcpy(&times[n++],rec,8);}else if(eh.type==PERF_RECORD_LOST)lost++;
   tail+=eh.size;
  }__sync_synchronize();h->data_tail=tail;
 }
 ioctl(fd,PERF_EVENT_IOC_DISABLE,0);for(unsigned i=0;i<n;i++)printf("%llu,%llx\n",(unsigned long long)times[i],(unsigned long long)ips[i]);fprintf(stderr,"samples=%u lost_records=%u\n",n,lost);munmap(m,size);close(fd);return 0;
}
