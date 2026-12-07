/* SPDX-License-Identifier: MIT. Bounded diagnostics; never log URLs/cookies. */
#ifndef ZX300_TRACE_H
#define ZX300_TRACE_H
#include <stdio.h>
#include <stdarg.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <time.h>
#ifndef ZX_DIAG_DIR
#define ZX_DIAG_DIR "/data/wiliwili-zx300/diagnostics"
#endif
static __attribute__((unused)) uint64_t zx_diag_ms(void) {
 struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static __attribute__((unused)) int zx_diag_verbose(void) {
 static uint64_t next;static int enabled;uint64_t n=zx_diag_ms();
 if(n>=next){enabled=access(ZX_DIAG_DIR "/verbose",F_OK)==0;next=n+1000;}return enabled;
}
static __attribute__((unused)) void zx_diag_log(const char* role,int critical,const char* format,...) {
 if(!critical&&!zx_diag_verbose())return;
 char path[256],old[256],line[768];struct stat st;
 mkdir(ZX_DIAG_DIR,0700);snprintf(path,sizeof(path),ZX_DIAG_DIR "/%s.log",role);
 if(!stat(path,&st)&&st.st_size>512*1024){snprintf(old,sizeof(old),ZX_DIAG_DIR "/%s.previous.log",role);rename(path,old);}
 int fd=open(path,O_WRONLY|O_APPEND|O_CREAT|O_CLOEXEC,0600);if(fd<0)return;
 int n=snprintf(line,sizeof(line),"%llu pid=%d ",(unsigned long long)zx_diag_ms(),(int)getpid());
 va_list ap;va_start(ap,format);int count=vsnprintf(line+n,sizeof(line)-n-2,format,ap);va_end(ap);
 if(count>0)n+=count<(int)sizeof(line)-n-2?count:(int)sizeof(line)-n-2;
 line[n++]='\n';ssize_t wrote=write(fd,line,n);(void)wrote;
 if(critical)fdatasync(fd);close(fd);
}
#endif
