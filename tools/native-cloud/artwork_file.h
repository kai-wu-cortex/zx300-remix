/* SPDX-License-Identifier: MIT. Validate the already opened file so a concurrent
 * atomic replacement cannot change what we serve. Leave it rewound for reads. */
#ifndef ZX_ARTWORK_FILE_H
#define ZX_ARTWORK_FILE_H
#include <stdbool.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <string.h>
#include <stdint.h>
#ifdef ZX300_RUST_LITE
extern uint32_t zx_artwork_fd_size(int fd,size_t file_bytes);
#endif
#define CLOUD_ART_MAX 1048576
/* The thumbnail namespace must never be accepted as an audio identifier. */
static inline bool artwork_key_valid(const char *key){
    if(!key)return false;
    if(*key=='a'||*key=='s')key++;
    size_t n=strlen(key);
    return n&&n<=18&&strspn(key,"0123456789")==n&&strspn(key,"0")!=n;
}
static inline bool artwork_details(int fd,size_t *bytes,const char **mime,uint32_t *dimensions){
    struct stat st;
    if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size<4||st.st_size>CLOUD_ART_MAX)return false;
    off_t n=st.st_size;
    unsigned char edge[8];
    if(lseek(fd,0,SEEK_SET)!=0||read(fd,edge,2)!=2)return false;
    bool jpeg=edge[0]==0xff&&edge[1]==0xd8;
    if(jpeg){
        if(lseek(fd,n-2,SEEK_SET)!=n-2||read(fd,edge,2)!=2||edge[0]!=0xff||edge[1]!=0xd9)return false;
    }else{
        if(n<24||read(fd,edge+2,6)!=6||memcmp(edge,"\211PNG\r\n\032\n",8)||
           lseek(fd,n-8,SEEK_SET)!=n-8||read(fd,edge,4)!=4||memcmp(edge,"IEND",4))return false;
    }
    uint32_t size=0;
#ifdef ZX300_RUST_LITE
    size=zx_artwork_fd_size(fd,(size_t)n);
    if(!size)return false;
#endif
    if(dimensions)*dimensions=size;
    if(bytes)*bytes=(size_t)n;
    if(mime)*mime=jpeg?"image/jpeg":"image/png";
    return lseek(fd,0,SEEK_SET)==0;
}
static inline bool artwork_info(int fd,size_t *bytes,const char **mime){
    return artwork_details(fd,bytes,mime,NULL);
}
static inline int artwork_open_sized(const char *path,size_t *bytes,const char **mime,uint32_t *dimensions){
    int flags=O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC;
#ifdef _WIN32
    flags|=O_BINARY;
#endif
    int fd=open(path,flags);
    if(fd<0||artwork_details(fd,bytes,mime,dimensions))return fd;
    close(fd);return -1;
}
static inline int artwork_open(const char *path,size_t *bytes,const char **mime){
    return artwork_open_sized(path,bytes,mime,NULL);
}
#endif
