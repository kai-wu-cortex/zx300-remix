/* SPDX-License-Identifier: MIT. Development-only single-stream worker.
 * The coordinator owns the NetEase download and the Sony library selection.
 * Default mode uses only /tmp. The separately built catalog lab can expose
 * one fresh read-only folder in MUSIC. No mode selects a song or opens PCM.
 * Coordinator: reader <stream> <total> <mp3|flac> <st_dev> <st_ino>
 * Pass unsigned decimal values from the producer's pinned descriptor. Keep
 * it open through ready. Only standalone replay omits both identity fields.
 * Optional final "stage" requires a pinned file. Until the parent sends A
 * and receives armed, no Sony file open is accepted. D works in either mode.
 * After ready, write one 'D' to stdin and KEEP BOTH PIPES OPEN. Keep the
 * download pinned and consume sample and "draining <handles> <pending>"
 * lines until "drained" and exit 0. The latter pair confirms ordinary
 * unmount and cleanup. EOF, other bytes, owner death and errors remain
 * emergency cancellation. Drain timeout (60 s) exits 18 without an ack.
 */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <time.h>
#include <sys/mount.h>
#include <sys/statfs.h>
#include <sys/prctl.h>
#include "rust-lite/policy.h"
#include "sony_stream_fs.h"
#include "sony_reader_identity.h"

static volatile sig_atomic_t stopping;
static void stopped(int sig){(void)sig;stopping=1;}
static uint64_t monotonic_ms(void){
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
/* PlayerService and MediaStoreService share a group. Authorize the group
 * to open this one track. Never promote it to confirmed playback here. */
static bool awaiting_binding;
static bool catalog;
static bool sony_group(uint32_t tid){
    if(awaiting_binding&&!catalog)return false;
    return ss_sony_group(tid);
}
struct ss_point {
    uint64_t handle,opened,at,offset;
    uint32_t length,tid,prefix;
    unsigned char bitmap[1032];
    size_t size;
};
static struct ss_point latest;
static void delivered(const struct ss_read *q,uint64_t opened,uint64_t at,uint32_t len,
                      uint32_t prefix,const unsigned char *map,size_t n){
    if(awaiting_binding)return; /* Metadata reads cannot attest playback. */
    latest.handle=q->fh;latest.opened=opened;latest.at=at;latest.offset=q->pos;
    latest.length=len;latest.tid=q->tid;latest.prefix=prefix;
    latest.size=map&&n==sizeof(latest.bitmap)?n:0;
    if(latest.size)memcpy(latest.bitmap,map,n);
}
static bool send_line(const char *data,int n){
    /* One bounded atomic pipe write. Losing the owner cancels the mount. */
    if(n<=0||n>=2560)return false;
    return write(STDOUT_FILENO,data,(size_t)n)==n;
}
static bool sample(struct ss_stream *s,struct zx_sony_history *pcm,uint64_t now){
    uint32_t v=zx_sony_pcm(pcm,now,1);
    bool pinned=s->feed.verified&&latest.length&&latest.prefix==s->feed.total;
    char msg[2560];
    int n=snprintf(msg,384,
        "sample %llu %llu %llu %llu %u %llu %u %u %u %llu %llu %u %u %u ",
        (unsigned long long)now,(unsigned long long)latest.handle,(unsigned long long)latest.opened,
        (unsigned long long)latest.at,latest.tid,(unsigned long long)latest.offset,latest.length,
        latest.prefix,pinned?2:(s->feed.verified||ranges_end(&s->feed.published,0)==s->feed.total)?1:0,
        (unsigned long long)pcm->trigger,
        (unsigned long long)pcm->pointer,pcm->tid,pcm->group,v);
    if(n<=0||n>=384)return false;
    /* Keep the publication at the exact read, not the newer clock sample.
     * Emit no affirmative service label for the shared reader process. */
    static const char hex[]="0123456789abcdef";
    if(pinned)msg[n++]='-';
    else for(size_t i=0;i<latest.size;i++){
        msg[n++]=hex[latest.bitmap[i]>>4];msg[n++]=hex[latest.bitmap[i]&15];
    }
    msg[n++]='\n';
    return send_line(msg,n);
}
static int serve(struct ss_stream *s,const char *root,pid_t parent,bool *drained){
    struct zx_sony_history pcm={0};
    uint64_t start=monotonic_ms(),last=0;
    unsigned last_handles=~0u,last_pending=~0u;
    bool announced=false;
    while(!stopping&&getppid()==parent){
        bool waiting=false;
        for(unsigned i=0;i<SS_QUEUE;i++)if(s->pending[i].unique)waiting=true;
        struct pollfd p[2]={{.fd=STDIN_FILENO,.events=POLLIN},{.fd=s->fuse,.events=POLLIN}};
        int k=poll(p,2,waiting||s->draining?40:250);
        if(k<0&&errno==EINTR)continue;
        if(k<0||p[1].revents&(POLLHUP|POLLERR|POLLNVAL))return 10;
        if((p[0].revents&(POLLHUP|POLLERR|POLLNVAL))||stopping||getppid()!=parent)return 0;
        uint64_t now=monotonic_ms();
        if(p[0].revents&POLLIN){
            char cmd;
            if(!announced||read(STDIN_FILENO,&cmd,1)!=1)return 0;
            if(cmd=='D')ss_begin_drain(s,now);
            else if(cmd=='A'&&awaiting_binding&&!s->draining&&!s->arming)s->arming=true;
            else return 0;
        }
        if((!announced&&now-start>3000)||(!s->next_handle&&now-start>90000))return 11;
        if((p[1].revents&POLLIN)&&!ss_request(s,now))return 12;
        if(!ss_drain(s,now))return 13;
        /* A scanner may still be closing the file after the ID appears.
         * A complete file still needs independent validation in the parent.
         * An expired source gets no ACK. The parent's existing
         * deadline sends D, so an outstanding read never forces lazy unmount. */
        if(ss_arm_idle(s)&&now>=start&&now-start<5000){
            if(!sony_feed_refresh(&s->feed))return 15;
            bool eligible=!s->feed.verified&&s->feed.mapped&&ranges_end(&s->feed.published,0)<s->feed.total;
#ifdef ZX_SONY_CATALOG_LAB
            if(catalog&&s->feed.verified)eligible=true;
#endif
            if(eligible){
                if(!send_line("armed\n",6))return 19;
                awaiting_binding=false;s->arming=false;
            }
        }
        if(s->initialized&&!announced){
            /* The producer can be replaced while the kernel negotiates INIT. */
            if(!sony_feed_refresh(&s->feed))return 15;
            char msg[384];
            int n=snprintf(msg,sizeof(msg),"ready %s/%s %u\n",root,s->name,s->feed.total);
            if(n>=(int)sizeof(msg)||!send_line(msg,n))return 14;
            announced=true;
        }
        if(s->draining){
            unsigned handles,pending;
            enum ss_phase phase=ss_phase(s,monotonic_ms(),&handles,&pending);
            if(phase==SS_TIMED_OUT)return 18;
            if(last_handles!=handles||last_pending!=pending){
                char msg[64];
                int n=snprintf(msg,sizeof(msg),"draining %u %u\n",handles,pending);
                if(n>=(int)sizeof(msg)||!send_line(msg,n))return 14;
                last_handles=handles;last_pending=pending;
            }
            /* The VFS may still have a transient reference, e.g. a LOOKUP
             * that raced the last RELEASE. Give it time to finish. */
            if(phase==SS_CAN_UNMOUNT&&!stopping&&getppid()==parent){
                if(!umount2(root,0)){*drained=true;return 0;}
                if(errno!=EBUSY&&errno!=EINTR)return 16;
            }
        }
        if(announced&&now-last>=500){
            /* Also notice producer failure while the Sony reader is silent. */
            if(!sony_feed_refresh(&s->feed)||!sample(s,&pcm,now))return 15;
            last=now;
        }
    }
    return 0;
}
int main(int argc,char **argv){
    struct stat in,out;
    struct statfs fs;
    struct sony_feed_job job;
    pid_t owner=getppid();
    if(argc==7&&!strcmp(argv[6],"stage")){awaiting_binding=true;argc=6;}
#ifdef ZX_SONY_CATALOG_LAB
    if(argc==7&&!strcmp(argv[6],"catalog")){
        if(statfs("/contents/MUSIC",&fs)||fs.f_type!=0x4d44)return 2;
        struct stat internal,music;
        if(lstat("/contents",&internal)||lstat("/contents/MUSIC",&music)||
           !S_ISDIR(internal.st_mode)||!S_ISDIR(music.st_mode)||internal.st_dev!=music.st_dev)return 2;
        awaiting_binding=catalog=true;argc=6;
    }
#endif
    if(!sony_feed_args(argc,argv,&job)||owner<=1||geteuid()!=0||fstat(0,&in)||fstat(1,&out)||
       !S_ISFIFO(in.st_mode)||!S_ISFIFO(out.st_mode)||statfs("/tmp",&fs)||fs.f_type!=0x01021994)return 2;
    signal(SIGTERM,stopped);signal(SIGINT,stopped);signal(SIGHUP,stopped);signal(SIGPIPE,SIG_IGN);
    if(prctl(PR_SET_PDEATHSIG,SIGTERM)||getppid()!=owner||
       fcntl(1,F_SETFL,fcntl(1,F_GETFL)|O_NONBLOCK)<0)return 3;
    static struct ss_stream s;
#ifdef ZX_SONY_CATALOG_LAB
    if(catalog&&!strcmp(argv[1],"@file")){
        if(!job.bound||!sony_feed_fixed(&s.feed,3,job.total))return 4;
        close(3);
        if(s.feed.pinned.st_dev!=job.dev||s.feed.pinned.st_ino!=job.ino||!sony_feed_codec(&s.feed,&job)){
            sony_feed_close(&s.feed);return 4;
        }
    }else
#endif
    if(!sony_feed_open_job(&s.feed,argv[1],&job))return 4;
    int result=5;
    bool drained=false;
    s.allow_open=sony_group;s.delivered=delivered;
    s.name=job.flac?"track.flac":"track.mp3";
    char root[48]="/tmp/zx-sony-stream-XXXXXX";
#ifdef ZX_SONY_CATALOG_LAB
    if(catalog)strcpy(root,"/contents/MUSIC/ZXStream-XXXXXX");
#endif
    umask(077);
    if(!mkdtemp(root)){result=40;goto done;}
    struct stat created;
    if(lstat(root,&created)||!S_ISDIR(created.st_mode)){result=17;goto done;}
    s.fuse=open("/dev/fuse",O_RDWR|O_NONBLOCK|O_CLOEXEC);
    if(s.fuse>=0){
        char opts[160];
        snprintf(opts,sizeof(opts),"fd=%d,rootmode=40000,user_id=0,group_id=0,allow_other,default_permissions,max_read=65536",s.fuse);
        if(stopping||getppid()!=owner)result=43;
        else if(mount("zx-sony-stream",root,"fuse",MS_RDONLY|MS_NOEXEC|MS_NODEV|MS_NOSUID,opts))result=42;
        else{
            result=serve(&s,root,owner,&drained);
            if(!drained&&umount2(root,MNT_DETACH))result=16;
        }
        close(s.fuse);
    }else result=41;
    struct stat current;
    if(lstat(root,&current)||!S_ISDIR(current.st_mode)||current.st_dev!=created.st_dev||
       current.st_ino!=created.st_ino||rmdir(root))result=17;
done:
    sony_feed_close(&s.feed);
    if(drained&&!result&&(stopping||getppid()!=owner||!send_line("drained\n",8)))return 19;
    return result;
}
