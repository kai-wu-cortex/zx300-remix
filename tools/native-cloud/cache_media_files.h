/* SPDX-License-Identifier: MIT. Same formats and limits as cloud_music.c.
 * Check edges and, in Rust builds, bounded header dimensions. No pixel decoding. */
#include "artwork_file.h"
static int media_open(const char *id,const char *ext,off_t limit,off_t *bytes){
    if(!native_id(id))return -1;
    char path[512];snprintf(path,sizeof(path),NCACHE "/%s.%s",id,ext);
    int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0)return -1;
    struct stat st;
    if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size<=0||st.st_size>limit){
        close(fd);return -1;
    }
    *bytes=st.st_size;
    return fd;
}
static bool media_cover(const char *id){
    if(!artwork_key_valid(id))return false;
    char path[512];snprintf(path,sizeof(path),NCACHE "/%s.jpg",id);
    int fd=artwork_open(path,NULL,NULL);
    if(fd<0)return false;
    close(fd);return true;
}
static bool media_lyrics(const char *id,char *out,size_t size){
    off_t n;
    int fd=media_open(id,"lrc",63999,&n);
    if(fd<0)return false;
    /* Read in small chunks when probing a non-current song. */
    char block[1024];
    bool ok=!out||(size_t)n<size,nonblank=false;
    size_t left=(size_t)n;
    while(ok&&left){
        size_t count=left<sizeof(block)?left:sizeof(block);
        char *buf=out?out+(size_t)n-left:block;
        ssize_t got=read(fd,buf,count);
        if(got<0&&errno==EINTR)continue;
        if(got<=0||memchr(buf,0,(size_t)got)){ok=false;break;}
        for(ssize_t i=0;!nonblank&&i<got;i++)if((unsigned char)buf[i]>32)nonblank=true;
        left-=(size_t)got;
    }
    close(fd);
    if(out&&size)out[ok&&nonblank?(size_t)n:0]=0;
    return ok&&nonblank;
}
