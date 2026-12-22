/* SPDX-License-Identifier: MIT. Called in the cache worker under .write.lock. */
#include "music_library.h"
#include "music_tags.h"
#include "lrc_format.h"
#ifndef _WIN32
#include <sys/syscall.h>
#endif
static void library_text(char *dst,const char *s,size_t limit,const char *fallback){
    if(!s)s="";
    size_t used=0;
    for(const unsigned char *p=(const unsigned char*)s;*p;){
        if(!used&&(*p==' '||*p=='.')){p++;continue;}
        size_t len=*p<128?1:*p>=0xc2&&*p<=0xdf?2:*p>=0xe0&&*p<=0xef?3:*p>=0xf0&&*p<=0xf4?4:0;
        if(!len)break;
        if(used+len>limit)break;
        for(size_t i=1;i<len;i++)if((p[i]&0xc0)!=0x80){len=0;break;}
        if(!len)break;
        if(*p<32||*p==127||strchr("/\\:*?\"<>|",*p))dst[used]='_';
        else memcpy(dst+used,p,len);
        used+=len;p+=len;
    }
    while(used&&(dst[used-1]==' '||dst[used-1]=='.'))used--;
    dst[used]=0;
    if(!used)snprintf(dst,limit+1,"%s",fallback);
}
static const char *library_extension(int fd){
    unsigned char b[4];if(pread(fd,b,sizeof(b),0)!=sizeof(b))return NULL;
    if(!memcmp(b,"fLaC",4))return "flac";
    if(!memcmp(b,"ID3",3)||(b[0]==255&&(b[1]&0xe6)==0xe2&&(b[1]&0x18)!=8&&
       (b[2]&0xf0)!=0xf0&&(b[2]&0x0c)!=0x0c))return "mp3";
    return NULL;
}
static bool library_identical(int source,const char *path,unsigned bytes){
    struct stat st;
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(fd<0)return false;
    bool same=!fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_size==(off_t)bytes;
    unsigned char a[16384],b[16384];
    for(unsigned at=0;same&&at<bytes;){
        size_t n=bytes-at;if(n>sizeof(a))n=sizeof(a);
        same=pread(fd,a,n,at)==(ssize_t)n&&pread(source,b,n,at)==(ssize_t)n&&!memcmp(a,b,n);
        at+=n;
    }
    close(fd);return same;
}
/* Older Walkman kernels and FAT may lack RENAME_NOREPLACE and hard links.
 * Only rename over a fresh reservation made by this writer. */
static int library_install(const char *part,const char *path){
#ifdef SYS_renameat2
    if(!syscall(SYS_renameat2,AT_FDCWD,part,AT_FDCWD,path,1))return 0;
    if(errno!=ENOSYS&&errno!=EINVAL&&errno!=EOPNOTSUPP)return -1;
#endif
    int f=open(path,O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC|O_WRONLY,0600);
    if(f<0)return -1;
    struct stat before,after;
    bool own=!fstat(f,&before)&&!lstat(path,&after)&&before.st_dev==after.st_dev&&
             before.st_ino==after.st_ino&&after.st_size==0&&S_ISREG(after.st_mode);
    close(f);
    if(!own){errno=EIO;return -1;}
    if(!rename(part,path))return 0;
    int error=errno;
    if(!lstat(path,&after)&&before.st_dev==after.st_dev&&before.st_ino==after.st_ino&&!after.st_size)unlink(path);
    errno=error;return -1;
}
static bool library_filename(char *name,const char *artist,const char *title,
                             const char *ext,unsigned copy){
    char a[81],t[137],suffix[16]="";
    library_text(a,artist,sizeof(a)-1,"未知歌手");library_text(t,title,sizeof(t)-1,"未命名歌曲");
    if(copy>1)snprintf(suffix,sizeof(suffix)," (%u)",copy);
    int len=snprintf(name,LIBRARY_NAME_SIZE,"%s - %s%s.%s",a,t,suffix,ext);
    return len>0&&len<LIBRARY_NAME_SIZE&&library_safe_name(name);
}
/* Publish only complete, non-empty lyrics beside the final audio, on the
 * same pinned volume. A missing companion never invalidates saved audio.
 * The no-replace install also protects a lyric added during publication. */
static void library_lyric_sidecar(const char *part,const char *dst,const char *id){
    char src[512],tmp[544];
    int n=snprintf(src,sizeof(src),NCACHE "/%s.lrc",id);
    if(n<0||(size_t)n>=sizeof(src))return;
    n=snprintf(tmp,sizeof(tmp),"%s.lrc",part);
    if(n<0||(size_t)n>=sizeof(tmp))return;
    int fd=open(src,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(fd<0)return;
    struct stat st;
    char *text=NULL;
    if(!fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_size>0&&st.st_size<=(off_t)ZX_LRC_MAX){
        size_t bytes=(size_t)st.st_size;
        char *raw=malloc(bytes+1);
        if(raw&&tag_read(fd,0,raw,bytes)&&!memchr(raw,0,bytes)){
            raw[bytes]=0;
            if(raw[strspn(raw," \t\r\n")])text=zx_lrc_two_digit(raw);
        }
        free(raw);
    }
    close(fd);
    if(!text)return;
    int out=open(tmp,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
    if(out>=0){
        bool ok=tag_write(out,text,strlen(text))&&!fsync(out);
        if(close(out))ok=false;
        if(!ok||library_install(tmp,dst))unlink(tmp);
    }
    free(text);
}
static bool library_publish(int source,const char *part,const char *directory,const char *id,const char *quality,
                            const char *artist,const char *title,unsigned bytes,char *name){
    const char *ext=library_extension(source);
    if(!ext||!cloud_quality_valid(quality)||(!directory&&!library_dirs(true)))return false;
    if(!library_marked(source,id))return false;
    char path[512],lyric[512];
    for(unsigned copy=1;copy<=99;copy++){
        if(!library_filename(name,artist,title,ext,copy))return false;
        int n=snprintf(path,sizeof(path),"%s/%s",directory?directory:LIBRARY_DIR,name);
        if(n<0||(size_t)n>=sizeof(path))return false;
        memcpy(lyric,path,(size_t)n+1);
        strcpy(strrchr(lyric,'.'),".lrc");
        struct stat st;
        if(!lstat(lyric,&st)){
            /* An existing user lyric reserves the whole basename. */
            if(library_identical(source,path,bytes))return true;
            continue;
        }
        if(errno!=ENOENT)return false;
        if(library_install(part,path)){
            if(errno!=EEXIST)return false;
            if(!library_identical(source,path,bytes))continue;
        }
        library_lyric_sidecar(part,lyric,id);
        return true;
    }
    return false;
}
