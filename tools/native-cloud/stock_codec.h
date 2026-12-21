/* SPDX-License-Identifier: MIT. Stock 2.02, not a PlayerService session.
 * Hash the fixed file in the read-only system image before loading any ABI.
 * The decoder process runs only one track. No shell or user-controlled path. */
#ifndef ZX_STOCK_CODEC_H
#define ZX_STOCK_CODEC_H
#include <sys/wait.h>
#include <sys/statvfs.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static bool stock_verified(bool flac){
 const char *file=flac?"/system/lib/libMtkOmxFlacDec.so":"/system/lib/libMtkOmxMp3Dec.so";
 const char *digest=flac?"7f6aafbd785595ef9f1b1cb35608a18b63c3ce6e0cde34363f887752cce2b447":
                          "48455f9416ec6bbb230a53890495b9685a2e7c2d0e32cc4b0472377f05fe0711";
 struct stat st;
 struct statvfs mount;
 if(lstat(file,&st)||!S_ISREG(st.st_mode)||st.st_size<=0||st.st_size>8*1024*1024||
    statvfs(file,&mount)||!(mount.f_flag&ST_RDONLY))return false;
 int pipefd[2];
 if(pipe2(pipefd,O_CLOEXEC))return false;
 pid_t child=fork();
 if(!child){
  if(dup2(pipefd[1],STDOUT_FILENO)<0)_exit(126);
  execl("/system/xbin/busybox","busybox","sha256sum",file,(char *)NULL);
  _exit(127);
 }
 close(pipefd[1]);
 if(child<0){close(pipefd[0]);return false;}
 int status=0;struct pollfd f={pipefd[0],POLLIN,0};char data[192];
 int ready=poll(&f,1,2500);
 ssize_t n=ready>0?read(f.fd,data,sizeof(data)):-1;
 close(f.fd);
 if(n<65)kill(child,SIGKILL);
 pid_t done;do{done=waitpid(child,&status,0);}while(done<0&&errno==EINTR);
 return done==child&&WIFEXITED(status)&&WEXITSTATUS(status)==0&&n>=65&&data[64]==' '&&!memcmp(data,digest,64);
}
extern void *zx_stock_mp3_new(void);
extern int zx_stock_mp3_reset(void *);
extern int zx_stock_mp3_read(void *,const unsigned char *,size_t,uint32_t,uint32_t,int16_t *,size_t,uint32_t *);
extern void zx_stock_mp3_delete(void *);
#include "stock_flac.h"
#endif
