/* SPDX-License-Identifier: MIT
 * Async single-track read-only FUSE frontend, for a dedicated worker.
 * The owner pins the download before serving requests and bounds its lifetime.
 * This module cannot mount a filesystem, select a song or touch audio. */
#ifndef ZX_SONY_STREAM_FS_H
#define ZX_SONY_STREAM_FS_H
#include <stddef.h>
#include "sony_feed.h"
#ifdef __linux__
#include <dirent.h>
#include <unistd.h>
#include <sys/uio.h>
#include <linux/fuse.h>
#endif

extern int32_t zx_sony_window(const uint8_t *,size_t,uint32_t,uint32_t,uint64_t,uint32_t,uint32_t *);
enum { SS_CHUNK=131072, SS_QUEUE=8, SS_INODE=2, SS_DRAIN_MS=60000 };
struct ss_read {
    uint64_t unique,fh,pos,since;
    uint32_t tid,count;
};
struct ss_stream {
    struct sony_feed feed;
    const char *name;
    int fuse;
    bool initialized,cancelled_reply,draining,arming;
    bool (*allow_open)(uint32_t);
    uint64_t handles[SS_QUEUE],next_handle,last_need;
    uint64_t dirs[SS_QUEUE],next_dir,drain_since;
    uint64_t opened[SS_QUEUE];
    void (*delivered)(const struct ss_read *,uint64_t,uint64_t,uint32_t,uint32_t,const unsigned char *,size_t);
    struct ss_read pending[SS_QUEUE];
    uint64_t blocks,live_blocks,stalls,demands;
    uint32_t last_missing;
    unsigned char data[SS_CHUNK];
};

/* Only the single FUSE event loop can change the live set. Neither an
 * inactive PCM clock nor FLUSH (one fd of possibly many) implies RELEASE.
 * Refuse new opens first, then keep serving the current file descriptions. */
static inline void ss_begin_drain(struct ss_stream *s,uint64_t now){
    if(s->draining)return;
    s->draining=true;s->arming=false;s->drain_since=now;
}
static inline uint64_t ss_acquire(struct ss_stream *s,bool dir,uint64_t now){
    uint64_t *slots=dir?s->dirs:s->handles;
    uint64_t *next=dir?&s->next_dir:&s->next_handle;
    if(s->draining||s->arming||*next==UINT64_MAX)return 0;
    for(unsigned i=0;i<SS_QUEUE;i++)if(!slots[i]){
        if(!dir)s->opened[i]=now;
        return slots[i]=++*next;
    }
    return 0;
}
static inline void ss_release(struct ss_stream *s,bool dir,uint64_t fh){
    uint64_t *slots=dir?s->dirs:s->handles;
    for(unsigned i=0;fh&&i<SS_QUEUE;i++)if(slots[i]==fh){
        slots[i]=0;
        if(!dir)s->opened[i]=0;
        return;
    }
}
static inline bool ss_handle(const struct ss_stream *s,uint64_t fh){
    for(unsigned i=0;fh&&i<SS_QUEUE;i++)if(s->handles[i]==fh)return true;
    return false;
}
/* Stop accepting fresh opens during the metadata -> playback barrier, but
 * continue servicing every read and RELEASE of the indexing client. */
static inline bool ss_arm_idle(const struct ss_stream *s){
    if(!s->arming||s->draining)return false;
    for(unsigned i=0;i<SS_QUEUE;i++)
        if(s->handles[i]||s->dirs[i]||s->pending[i].unique)return false;
    return true;
}
enum ss_phase { SS_RUNNING, SS_WAIT_RELEASE, SS_CAN_UNMOUNT, SS_TIMED_OUT };
static inline enum ss_phase ss_phase(const struct ss_stream *s,uint64_t now,
                                     unsigned *handles,unsigned *pending){
    *handles=0;*pending=0;
    for(unsigned i=0;i<SS_QUEUE;i++){
        *handles+=(s->handles[i]!=0)+(s->dirs[i]!=0);
        *pending+=s->pending[i].unique!=0;
    }
    if(!s->draining)return SS_RUNNING;
    if(now<s->drain_since||now-s->drain_since>=SS_DRAIN_MS)return SS_TIMED_OUT;
    return *handles||*pending?SS_WAIT_RELEASE:SS_CAN_UNMOUNT;
}

#ifdef __linux__
static bool ss_reply(struct ss_stream *s,uint64_t id,int error,const void *body,size_t n){
    struct fuse_out_header hdr={.len=sizeof(hdr)+n,.error=-error,.unique=id};
    struct iovec reply[]={{&hdr,sizeof(hdr)},{(void *)body,n}};
    ssize_t k;
    do{k=writev(s->fuse,reply,n?2:1);}while(k<0&&errno==EINTR);
    s->cancelled_reply=k<0&&errno==ENOENT;
    return k==(ssize_t)hdr.len||s->cancelled_reply;
}
static void ss_attr(const struct ss_stream *s,struct fuse_attr *a,uint64_t node){
    a->ino=node;a->blksize=4096;
    a->mode=node==SS_INODE?S_IFREG|0444:S_IFDIR|0555;
    a->nlink=node==SS_INODE?1:2;
    a->size=node==SS_INODE?s->feed.total:4096;
    a->blocks=(a->size+511)/512;
}
/* Do not let one stalled decoder read prevent lookups, release, interrupt,
 * or a second reader's seek into an already published block. */
static bool ss_drain(struct ss_stream *s,uint64_t now){
    bool have=false;
    for(unsigned i=0;i<SS_QUEUE;i++)if(s->pending[i].unique)have=true;
    if(!have)return true;
    uint32_t prefix=0,need=0;
    unsigned char map[1032];
    size_t n=0;
    bool valid=sony_feed_snapshot(&s->feed,&prefix,map,&n);
    uint64_t oldest=UINT64_MAX;
    for(unsigned i=0;i<SS_QUEUE;i++){
        struct ss_read *q=&s->pending[i];
        if(!q->unique)continue;
        uint32_t missing=0;
        int size=valid&&ss_handle(s,q->fh)?
            zx_sony_window(n?map:NULL,n,s->feed.total,prefix,q->pos,q->count,&missing):-1;
        /* Allow the downloader's connection/low-speed retry window. An
         * explicit cancellation or invalid publication still stops at once. */
        if(size==-2&&now>=q->since&&now-q->since<45000){
            if(q->since<oldest){oldest=q->since;need=missing;}
            continue;
        }
        int err=size<0?(size==-2?ETIMEDOUT:EIO):0;
        if(size>0){
            ssize_t got;
            do{got=pread(s->feed.fd,s->data,(size_t)size,(off_t)q->pos);}while(got<0&&errno==EINTR);
            if(got!=size)err=EIO;
        }
        if(!ss_reply(s,q->unique,err,s->data,err?0:(size_t)size))return false;
        if(!err&&size>0&&!s->cancelled_reply){
            s->blocks++;
            if(!s->feed.verified&&s->feed.prefix<s->feed.total&&
               (!s->feed.mapped||ranges_end(&s->feed.published,0)<s->feed.total)){
                s->live_blocks++;
            }else if(!s->feed.verified){
                q->unique=0;continue;
            }
            if(s->delivered)for(unsigned j=0;j<SS_QUEUE;j++)if(s->handles[j]==q->fh)
                s->delivered(q,s->opened[j],now,(uint32_t)size,prefix,n?map:NULL,n);
        }
        q->unique=0;
    }
    if(oldest!=UINT64_MAX&&(!s->last_need||now-s->last_need>=250||need!=s->last_missing)){
        if(!sony_feed_need(&s->feed,need))return false;
        s->last_need=now;s->last_missing=need;s->demands++;
    }
    return valid;
}
static inline bool ss_request(struct ss_stream *s,uint64_t now){
    struct {struct fuse_in_header h;unsigned char body[8192];} msg;
    ssize_t got=read(s->fuse,&msg,sizeof(msg));
    if(got<0)return errno==EINTR||errno==EAGAIN||errno==ENOENT;
    if(got<(ssize_t)sizeof(msg.h)||(uint32_t)got!=msg.h.len)return false;
    size_t len=(size_t)got-sizeof(msg.h);
    uint64_t node=msg.h.nodeid,id=msg.h.unique;
    if(msg.h.opcode==FUSE_FORGET||msg.h.opcode==FUSE_BATCH_FORGET)return true;
    if(msg.h.opcode==FUSE_DESTROY)return false;
    if(msg.h.opcode==FUSE_INIT){
        uint32_t v[2];
        if(s->initialized||len<16)return false;
        memcpy(v,msg.body,sizeof(v));
        if(v[0]!=7||v[1]<12)return false;
        struct fuse_init_out init={.major=7,.minor=v[1]<22?v[1]:22,
            .max_readahead=0,.max_write=4096,.max_background=4,.congestion_threshold=3};
        s->initialized=true;
        return ss_reply(s,id,0,&init,24); /* protocol 7.12 to 7.22 */
    }
    if(!s->initialized)return false;
    if(msg.h.opcode==FUSE_INTERRUPT){
        struct fuse_interrupt_in in;
        if(len<sizeof(in))return false;
        memcpy(&in,msg.body,sizeof(in));
        for(unsigned i=0;i<SS_QUEUE;i++)if(in.unique&&s->pending[i].unique==in.unique){
            s->pending[i].unique=0;
            return ss_reply(s,in.unique,EINTR,NULL,0);
        }
        return ss_reply(s,id,EAGAIN,NULL,0);
    }
    if(node!=FUSE_ROOT_ID&&node!=SS_INODE)return ss_reply(s,id,ENOENT,NULL,0);
    switch(msg.h.opcode){
    case FUSE_LOOKUP:{
        if(node!=FUSE_ROOT_ID||len!=strlen(s->name)+1||memcmp(s->name,msg.body,len))
            return ss_reply(s,id,ENOENT,NULL,0);
        struct fuse_entry_out e={.nodeid=SS_INODE,.generation=1,.entry_valid=1,.attr_valid=1};
        ss_attr(s,&e.attr,SS_INODE);
        return ss_reply(s,id,0,&e,sizeof(e));
    }
    case FUSE_GETATTR:{
        struct fuse_attr_out a={.attr_valid=1};
        ss_attr(s,&a.attr,node);
        return ss_reply(s,id,0,&a,sizeof(a));
    }
    case FUSE_STATFS:{
        struct fuse_statfs_out a={.st={.blocks=(s->feed.total+4095)/4096,.files=2,
            .bsize=4096,.namelen=255,.frsize=4096}};
        return ss_reply(s,id,0,&a,sizeof(a));
    }
    case FUSE_OPEN:case FUSE_OPENDIR:{
        struct fuse_open_in in;
        if(len<sizeof(in))return false;
        memcpy(&in,msg.body,sizeof(in));
        if((in.flags&(O_ACCMODE|O_TRUNC))!=O_RDONLY)return ss_reply(s,id,EROFS,NULL,0);
        bool dir=msg.h.opcode==FUSE_OPENDIR;
        if(s->draining)return ss_reply(s,id,ESHUTDOWN,NULL,0);
        if(s->arming)return ss_reply(s,id,EAGAIN,NULL,0);
        if(!dir){
            if(node!=SS_INODE)return ss_reply(s,id,EISDIR,NULL,0);
            if(s->allow_open&&!s->allow_open(msg.h.pid))return ss_reply(s,id,EACCES,NULL,0);
        }else if(node!=FUSE_ROOT_ID)return ss_reply(s,id,ENOTDIR,NULL,0);
        struct fuse_open_out out={.fh=ss_acquire(s,dir,now)};
        if(!out.fh)return ss_reply(s,id,EMFILE,NULL,0);
        bool sent=ss_reply(s,id,0,&out,sizeof(out));
        if(!sent||s->cancelled_reply)ss_release(s,dir,out.fh);
        return sent;
    }
    case FUSE_READDIR:{
        struct fuse_read_in in;
        if(len<sizeof(in)||node!=FUSE_ROOT_ID)return false;
        memcpy(&in,msg.body,sizeof(in));
        const char *names[]={".","..",s->name};
        union {uint64_t align;unsigned char bytes[512];} out={0};
        size_t used=0;
        for(uint64_t i=in.offset;i<3;i++){
            size_t n=strlen(names[i]),sz=FUSE_DIRENT_ALIGN(FUSE_NAME_OFFSET+n);
            if(used+sz>in.size||used+sz>sizeof(out.bytes))break;
            struct fuse_dirent *d=(void *)(out.bytes+used);
            d->ino=i<2?FUSE_ROOT_ID:SS_INODE;d->off=i+1;d->type=i<2?DT_DIR:DT_REG;
            d->namelen=n;memcpy(d->name,names[i],n);used+=sz;
        }
        return ss_reply(s,id,0,out.bytes,used);
    }
    case FUSE_READ:{
        struct fuse_read_in in;
        if(len<sizeof(in)||node!=SS_INODE)return false;
        memcpy(&in,msg.body,sizeof(in));
        if(!ss_handle(s,in.fh)||in.size>SS_CHUNK)return ss_reply(s,id,EIO,NULL,0);
        for(unsigned i=0;i<SS_QUEUE;i++)if(!s->pending[i].unique){
            s->pending[i]=(struct ss_read){id,in.fh,in.offset,now,msg.h.pid,in.size};
            bool ok=ss_drain(s,now);
            if(s->pending[i].unique)s->stalls++;
            return ok;
        }
        return ss_reply(s,id,EBUSY,NULL,0);
    }
    case FUSE_RELEASE:case FUSE_RELEASEDIR:{
        struct fuse_release_in in;
        if(len<sizeof(in))return false;
        memcpy(&in,msg.body,sizeof(in));
        ss_release(s,msg.h.opcode==FUSE_RELEASEDIR,in.fh);
        return ss_reply(s,id,0,NULL,0);
    }
    case FUSE_FLUSH:case FUSE_FSYNC:case FUSE_FSYNCDIR:
        return ss_reply(s,id,0,NULL,0);
    case FUSE_GETXATTR:case FUSE_LISTXATTR:
        return ss_reply(s,id,ENODATA,NULL,0);
    default:return ss_reply(s,id,ENOSYS,NULL,0);
    }
}
#endif /* __linux__ */
#endif
