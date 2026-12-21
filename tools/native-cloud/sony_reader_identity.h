/* SPDX-License-Identifier: MIT. Sony 2.02 shared reader group only. */
#ifndef ZX_SONY_READER_IDENTITY_H
#define ZX_SONY_READER_IDENTITY_H
extern uint32_t zx_sony_reader_kind(uint32_t,const char *,size_t);
static inline bool ss_sony_group(uint32_t tid){
    char path[64],image[128],cmd[512];
    static const char exe[]="/system/vendor/sony/bin/hagodaemon";
    if(tid<=1)return false;
    snprintf(path,sizeof(path),"/proc/%u/exe",tid);
    if(readlink(path,image,sizeof(image))!=(ssize_t)(sizeof(exe)-1)||
       memcmp(image,exe,sizeof(exe)-1))return false;
    snprintf(path,sizeof(path),"/proc/%u/cmdline",tid);
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return false;
    ssize_t n=read(fd,cmd,sizeof(cmd));
    close(fd);
    return n>0&&(size_t)n<sizeof(cmd)&&zx_sony_reader_kind(1,cmd,(size_t)n)==1;
}
#endif
