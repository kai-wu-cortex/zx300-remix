/* SPDX-License-Identifier: MIT
 * One reader, one generation of an active NetEase download. The caller
 * supplies the exact announced path and expected total, cancels the reader
 * on a queue change, and applies a bounded stall timeout if the producer
 * vanishes without publishing failure. Only the .request mailbox is writable.
 * Linux callers need POSIX.1-2008 interfaces. No audio bytes are copied here. */
#ifndef ZX_SONY_FEED_H
#define ZX_SONY_FEED_H
#include <stdbool.h>
#include <fcntl.h>
#include <sys/stat.h>
#include "stream_ranges.h"
#ifdef _WIN32
#include <io.h>
#endif

#ifndef SONY_FEED_ROOT
#define SONY_FEED_ROOT "/contents/.astrapod-zx300/cloud"
#endif

_Static_assert(sizeof(struct stream_ranges)==1032, "unexpected ZXR1 layout");
struct sony_feed {
    int fd;
    char path[512];
    uint32_t total, prefix, length;
    bool mapped, verified, failed;
    struct stream_ranges published;
#if defined(__linux__) && defined(ZX_SONY_CATALOG_LAB)
    bool fixed;
    struct stat pinned;
#endif
};

/* The coordinator holds its read-only descriptor until the worker sends
 * ready. Use 64-bit wire values even on the 32-bit target. Never truncate a
 * supplied number to the target's dev_t/ino_t or silently drop one field. */
struct sony_feed_job {
    uint64_t dev,ino;
    uint32_t total;
    bool flac,bound;
};
static inline bool sony_feed_decimal(const char *p,uint64_t *out){
    if(!p||*p<'1'||*p>'9')return false;
    uint64_t value=0;
    for(;*p;p++){
        if(*p<'0'||*p>'9')return false;
        unsigned digit=(unsigned)(*p-'0');
        if(value>(UINT64_MAX-digit)/10u)return false;
        value=value*10u+digit;
    }
    *out=value;return true;
}
static inline bool sony_feed_args(int argc,char *const argv[],struct sony_feed_job *out){
    if(!out||!argv||(argc!=4&&argc!=6)||!argv[1]||!argv[3])return false;
    uint64_t total;
    if(!sony_feed_decimal(argv[2],&total)||total>CLOUD_AUDIO_MAX)return false;
    struct sony_feed_job job={.total=(uint32_t)total,.flac=!strcmp(argv[3],"flac"),.bound=argc==6};
    if(!job.flac&&strcmp(argv[3],"mp3"))return false;
    if(job.bound&&(!sony_feed_decimal(argv[4],&job.dev)||!sony_feed_decimal(argv[5],&job.ino)))return false;
    *out=job;return true;
}

static inline bool sony_feed_name(const char *path){
    static const char start[]=SONY_FEED_ROOT "/stream-";
    if(!path || strncmp(path,start,sizeof(start)-1))return false;
    const char *id=path+sizeof(start)-1;
    size_t n=strspn(id,"0123456789");
    if(!n||n>18||id[n]!='-')return false;
    const char *pid=id+n+1;
    n=strspn(pid,"0123456789");
    return n && n<=10 && *pid!='0' && !strcmp(pid+n,".mp3") &&
           strlen(path)<sizeof(((struct sony_feed *)0)->path);
}

/* A fresh lookup must still identify the pinned, single-link regular file.
 * In particular, replacing a path with a new file of equal size is fatal. */
#ifdef _WIN32
/* Host fixtures allow producer renames while our old handle remains open. */
static inline int sony_feed_ro(const char *path){
    HANDLE h=CreateFileA(path,GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                         NULL,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,NULL);
    if(h==INVALID_HANDLE_VALUE){
        errno=GetLastError()==ERROR_FILE_NOT_FOUND?ENOENT:EIO;return -1;
    }
    BY_HANDLE_FILE_INFORMATION st;
    if(!GetFileInformationByHandle(h,&st)||st.nNumberOfLinks!=1 ||
       (st.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))){
        CloseHandle(h);errno=EINVAL;return -1;
    }
    int fd=_open_osfhandle((intptr_t)h,_O_RDONLY|_O_BINARY);
    if(fd<0)CloseHandle(h);
    return fd;
}
static inline bool sony_feed_same(struct sony_feed *s,uint32_t *length){
    int probe=sony_feed_ro(s->path);
    if(probe<0)return false;
    BY_HANDLE_FILE_INFORMATION a,b;
    bool ok=GetFileInformationByHandle((HANDLE)_get_osfhandle(s->fd),&a) &&
            GetFileInformationByHandle((HANDLE)_get_osfhandle(probe),&b) &&
            a.dwVolumeSerialNumber==b.dwVolumeSerialNumber &&
            a.nFileIndexHigh==b.nFileIndexHigh && a.nFileIndexLow==b.nFileIndexLow &&
            !a.nFileSizeHigh && a.nFileSizeLow<=s->total && a.nFileSizeLow>=s->length;
    if(ok)*length=a.nFileSizeLow;
    _close(probe);
    return ok;
}
#else
static inline int sony_feed_ro(const char *path){
    int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
    struct stat st;
    if(fd>=0){
        int rc=fstat(fd,&st);
        if(rc||!S_ISREG(st.st_mode)||st.st_nlink!=1){
            int why=rc?errno:(S_ISREG(st.st_mode)&&!st.st_nlink?EAGAIN:EINVAL);
            close(fd);errno=why;return -1;
        }
    }
    return fd;
}
static inline bool sony_feed_same(struct sony_feed *s,uint32_t *length){
    struct stat pin,live;
    if(lstat(s->path,&live)||!S_ISREG(live.st_mode)||live.st_nlink!=1||
       fstat(s->fd,&pin)||pin.st_dev!=live.st_dev||pin.st_ino!=live.st_ino||
       pin.st_nlink!=1||pin.st_size<0||(uint64_t)pin.st_size>s->total||
       (uint64_t)pin.st_size<s->length)return false;
    *length=(uint32_t)pin.st_size;
    return true;
}
#endif

static inline bool sony_feed_identity(int fd,uint64_t *dev,uint64_t *ino){
#ifdef _WIN32
    BY_HANDLE_FILE_INFORMATION st;
    if(!GetFileInformationByHandle((HANDLE)_get_osfhandle(fd),&st)||st.nNumberOfLinks!=1)return false;
    *dev=st.dwVolumeSerialNumber;
    *ino=((uint64_t)st.nFileIndexHigh<<32)|st.nFileIndexLow;
#else
    struct stat st;
    if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_nlink!=1)return false;
    *dev=st.st_dev;*ino=st.st_ino;
#endif
    return *dev&&*ino;
}

/* Read a whole atomically published sidecar. -2 denotes only ENOENT. */
static inline int sony_feed_read(const char *base,const char *suffix,void *dst,size_t cap){
    char path[544];
    if(snprintf(path,sizeof(path),"%s%s",base,suffix)>=(int)sizeof(path))return -1;
    int fd=sony_feed_ro(path);
    /* A publisher may atomically replace the sidecar between open and
     * fstat. Retry only that snapshot, never follow a new audio inode. */
    if(fd<0&&(errno==EAGAIN||errno==EINTR))fd=sony_feed_ro(path);
    if(fd<0)return errno==ENOENT?-2:-1;
    FILE *in=fdopen(fd,"rb");
    if(!in){close(fd);return -1;}
    size_t n=fread(dst,1,cap,in);
    int result=(fgetc(in)==EOF && !ferror(in))?(int)n:-1;
    if(fclose(in))return -1;
    return result;
}

static inline bool sony_feed_number(const char **p,uint32_t *result){
    const char *start=*p;
    uint32_t number=0;
    while(**p>='0'&&**p<='9'){
        unsigned digit=(unsigned)(**p-'0');
        if(number>(CLOUD_AUDIO_MAX-digit)/10u)return false;
        number=number*10+digit;
        ++*p;
    }
    if(*p==start||**p!=' ')return false;
    ++*p;*result=number;return true;
}

static inline bool sony_feed_state(struct sony_feed *s,uint32_t *prefix,bool *verified){
    char buf[48];
    int count=sony_feed_read(s->path,".state",buf,sizeof(buf)-1);
    if(count<=0)return false;
    buf[count]='\0';
    const char *p=buf;uint32_t total;
    if(!sony_feed_number(&p,prefix)||!sony_feed_number(&p,&total)||
       buf+count-p!=2||p[1]!='\n'||(*p!='0'&&*p!='1')||total!=s->total||
       *prefix<s->prefix||*prefix>total)return false;
    *verified=*p=='1';
    return *verified ? *prefix==total : !s->verified;
}

static inline bool sony_feed_refresh(struct sony_feed *s){
#if defined(__linux__) && defined(ZX_SONY_CATALOG_LAB)
    if(s->fixed){
        struct stat st;
        return s->verified&&!s->failed&&!fstat(s->fd,&st)&&S_ISREG(st.st_mode)&&
            st.st_nlink==1&&(uint64_t)st.st_size==s->total&&st.st_dev==s->pinned.st_dev&&
            st.st_ino==s->pinned.st_ino&&st.st_mtim.tv_sec==s->pinned.st_mtim.tv_sec&&
            st.st_mtim.tv_nsec==s->pinned.st_mtim.tv_nsec&&st.st_ctim.tv_sec==s->pinned.st_ctim.tv_sec&&
            st.st_ctim.tv_nsec==s->pinned.st_ctim.tv_nsec;
    }
#endif
    uint32_t prefix,length;
    bool verified;
    struct stream_ranges next;
    if(!sony_feed_state(s,&prefix,&verified))return false;
    int n=sony_feed_read(s->path,".ranges",&next,sizeof(next));
    if(!sony_feed_same(s,&length)||prefix>length)return false;
    if(n==-2){
        if(s->mapped)return false;
    }else{
        if(n!=(int)sizeof(next)||next.magic!=STREAM_RANGE_MAGIC||next.total!=s->total||
           ranges_end(&next,0)<prefix)return false;
        /* Bitmap may be newer than .state, but may never lose an old bit
         * or claim non-existent bytes, including a truncated final block. */
        uint32_t blocks=length/STREAM_BLOCK+(length==s->total && length%STREAM_BLOCK!=0);
        for(size_t i=0;i<sizeof(next.bits);i++){
            unsigned allowed=blocks>=8?255u:((1u<<blocks)-1u);
            if((s->published.bits[i]&~next.bits[i])||(next.bits[i]&~allowed))return false;
            blocks=blocks>=8?blocks-8:0;
        }
        s->mapped=true;s->published=next;
    }
    s->prefix=prefix;s->length=length;s->verified=verified;
    return true;
}

static inline void sony_feed_close(struct sony_feed *s){
    if(!s)return;
    if(s->fd>=0&&s->path[0])close(s->fd);
    s->fd=-1;s->failed=true;
}

#if defined(__linux__) && defined(ZX_SONY_CATALOG_LAB)
/* A separate feed for a finalized cache. No file name from the cache ever
 * reaches the reader. Retain our own read-only copy of the descriptor. */
static inline bool sony_feed_fixed(struct sony_feed *s,int fd,uint32_t bytes){
    int flags=fcntl(fd,F_GETFL);
    if(flags<0||(flags&O_ACCMODE)!=O_RDONLY||!bytes||bytes>CLOUD_AUDIO_MAX)return false;
    memset(s,0,sizeof(*s));
    s->fd=fcntl(fd,F_DUPFD_CLOEXEC,4);
    if(s->fd<0)return false;
    strcpy(s->path,"@file");
    s->verified=s->fixed=true;s->total=s->prefix=s->length=bytes;
    if(!fstat(s->fd,&s->pinned)&&s->pinned.st_dev&&s->pinned.st_ino&&sony_feed_refresh(s))return true;
    sony_feed_close(s);return false;
}
#endif

static inline bool sony_feed_pin(struct sony_feed *s,const char *path,uint32_t total,
                                 const struct sony_feed_job *job){
    if(!s)return false;
    memset(s,0,sizeof(*s));s->fd=-1;
    if(!total||total>CLOUD_AUDIO_MAX||!sony_feed_name(path))return false;
    memcpy(s->path,path,strlen(path)+1);s->total=total;
    s->fd=sony_feed_ro(path);
    if(s->fd>=0&&job&&job->bound){
        uint64_t dev,ino;
        if(!sony_feed_identity(s->fd,&dev,&ino)||dev!=job->dev||ino!=job->ino){
            sony_feed_close(s);return false;
        }
    }
    if(s->fd>=0 && sony_feed_refresh(s))return true;
    sony_feed_close(s);return false;
}
static inline bool sony_feed_open(struct sony_feed *s,const char *path,uint32_t total){
    return sony_feed_pin(s,path,total,NULL);
}

/* Check only flushed bytes. A .mp3 temporary file may contain FLAC, and
 * ID3 alone does not identify Layer III. Never seek into an unpublished
 * window to guess the format of an unusually large tag. */
static inline bool sony_feed_header(const struct sony_feed *s,uint32_t at,unsigned char *h,unsigned n){
    if(at>s->prefix||n>s->prefix-at)return false;
#ifdef _WIN32
    return _lseeki64(s->fd,at,SEEK_SET)==at&&_read(s->fd,h,n)==(int)n;
#else
    return pread(s->fd,h,n,(off_t)at)==(ssize_t)n;
#endif
}
static inline bool sony_feed_codec(const struct sony_feed *s,const struct sony_feed_job *job){
    unsigned char h[10];
    if(!sony_feed_header(s,0,h,sizeof(h)))return false;
    if(!job->bound) /* Keep the standalone replay probe's original gate. */
        return job->flac?!memcmp(h,"fLaC",4):
               !memcmp(h,"ID3",3)||(h[0]==255&&(h[1]&0xe0)==0xe0);
    if(job->flac)
        return !memcmp(h,"fLaC",4)&&!(h[4]&0x7f)&&!h[5]&&!h[6]&&h[7]==34;
    /* Unlike FLAC, the MP3 producer reserves its full logical length. */
    if(s->length!=s->total)return false;
    if(!memcmp(h,"ID3",3)){
        if(h[3]<2||h[3]>4||h[4]==255||(h[5]&(0xffu>>h[3])))return false;
        uint32_t tag=0;
        for(int i=6;i<10;i++){
            if(h[i]&0x80)return false;
            tag=(tag<<7)|h[i];
        }
        if(!sony_feed_header(s,tag+((h[5]&16)?20u:10u),h,4))return false;
    }
    return h[0]==0xff&&(h[1]&0xe6)==0xe2&&(h[1]&0x18)!=8&&
           (h[2]>>4)>0&&(h[2]>>4)<15&&(h[2]&12)!=12&&(h[3]&3)!=2;
}
static inline bool sony_feed_open_job(struct sony_feed *s,const char *path,const struct sony_feed_job *job){
    if(!job||!sony_feed_pin(s,path,job->total,job))return false;
    if(s->mapped&&!s->verified&&s->prefix>=16384&&s->prefix<s->total&&
       (!job->bound||ranges_end(&s->published,0)<s->total)&&sony_feed_codec(s,job))return true;
    sony_feed_close(s);return false;
}

/* Pass NULL to zx_sony_range when *n==0. For legacy sequential streams
 * only the published prefix is readable. The map can reach EOF just before
 * the matching .state rename. In either case hold back the last byte until
 * the digest succeeds. A disjoint tail remains available for metadata. */
static inline bool sony_feed_snapshot(struct sony_feed *s,uint32_t *prefix,
                                      unsigned char map[1032],size_t *n){
    if(!s||!prefix||!map||!n)return false;
    *prefix=0;*n=0;
    if(s->fd<0||s->failed)return false;
    if(!sony_feed_refresh(s)){s->failed=true;return false;}
    *prefix=s->prefix;
    if(s->mapped){memcpy(map,&s->published,sizeof(s->published));*n=sizeof(s->published);}
    if(!s->verified&&(s->prefix==s->total||
                      (s->mapped&&ranges_end(&s->published,0)==s->total))){
        if(*prefix==s->total)--*prefix;
        if(s->mapped){
            unsigned b=(s->total-1)/STREAM_BLOCK;
            map[8+b/8]&=(unsigned char)~(1u<<(b%8));
        }
    }
    return true;
}

static inline bool sony_feed_need(struct sony_feed *s,uint32_t missing){
    if(!s||s->fd<0||s->failed||missing>=s->total)return false;
    if(!sony_feed_refresh(s)){s->failed=true;return false;}
    if(missing<s->prefix||!s->mapped||ranges_has(&s->published,missing))return true;
    /* Single-consumer mailbox. Do not truncate an unexpected staging file. */
    char tmp[544];
    snprintf(tmp,sizeof(tmp),"%s.request.next",s->path);
#ifdef _WIN32
    bool vacant=GetFileAttributesA(tmp)==INVALID_FILE_ATTRIBUTES&&GetLastError()==ERROR_FILE_NOT_FOUND;
#else
    struct stat st;
    bool vacant=lstat(tmp,&st)<0&&errno==ENOENT;
    snprintf(tmp,sizeof(tmp),"%s.request",s->path);
    if(lstat(tmp,&st)==0)vacant=vacant&&S_ISREG(st.st_mode)&&st.st_nlink==1;
    else if(errno!=ENOENT)vacant=false;
#endif
    if(!vacant||!ranges_request(s->path,s->total,missing)||!sony_feed_refresh(s)){
        s->failed=true;return false;
    }
    return true;
}

#endif
