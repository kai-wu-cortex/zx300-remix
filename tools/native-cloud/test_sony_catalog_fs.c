/* SPDX-License-Identifier: MIT. Explicit ARM lab only. One fixed synthetic
 * input, one newly created folder, one child requesting one ScanFile.
 * No playback, existing directory, path arguments or persistent helper. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#define SONY_FEED_ROOT "."
#define DATA "./stream-123-456.mp3"
#define MOUNT "/contents/MUSIC/ZXStream-V7r4D9"
#include <sys/mount.h>
#include <sys/statfs.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <signal.h>
#include <time.h>
#include <poll.h>
#include "sony_stream_fs.h"
#include "sony_reader_identity.h"
#include "test_sony_publish.h"

static volatile sig_atomic_t stop;
static void halt(int sig){(void)sig;stop=1;}
static uint64_t clock_ms(void){
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static unsigned reads,bytes,partial_reads;
static void delivered(const struct ss_read *q,uint64_t opened,uint64_t at,uint32_t len,
                      uint32_t prefix,const unsigned char *map,size_t size){
    (void)q;(void)opened;(void)at;(void)map;(void)size;
    reads++;bytes+=len;
    if(prefix<447151)partial_reads++;
}
static bool preserve(int input,int dir){
    unsigned char buf[8192];
    int out=openat(dir,"track.flac",O_CREAT|O_EXCL|O_NOFOLLOW|O_WRONLY|O_CLOEXEC,0600);
    if(out<0)return false;
    int n,at=0;
    while((n=pread(input,buf,sizeof(buf),at))>0){
        if(write(out,buf,n)!=n)break;
        at+=n;
    }
    bool ok=n==0&&at==447151&&!fsync(out);
    return !close(out)&&ok;
}
int main(int argc,char **argv){
    (void)argv;
    struct statfs fs;
    struct stat cwd,internal,music,st,created;
    if(argc!=1||geteuid()!=0||lstat(".",&cwd)||cwd.st_uid||(cwd.st_mode&0777)!=0700||
       statfs(".",&fs)||fs.f_type!=0x01021994||lstat("/contents",&internal)||
       lstat("/contents/MUSIC",&music)||!S_ISDIR(internal.st_mode)||!S_ISDIR(music.st_mode)||
       internal.st_dev!=music.st_dev||statfs("/contents/MUSIC",&fs)||fs.f_type!=0x4d44)return 2;
    int input=sony_feed_ro("silence.flac");
    if(input<0||fstat(input,&st)||st.st_size!=447151||lstat("index",&st)||
       !S_ISREG(st.st_mode)||st.st_uid||(st.st_mode&0777)!=0700)return 3;
    static struct ss_stream s;
    s.fuse=-1;s.name="track.flac";s.allow_open=ss_sony_group;s.delivered=delivered;
    struct stream_ranges blocks;
    umask(077);setvbuf(stdout,NULL,_IONBF,0);
    signal(SIGTERM,halt);signal(SIGINT,halt);signal(SIGHUP,halt);
    int dest=open(DATA,O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(dest<0||!ranges_init(&blocks,447151)||!publish(input,dest,&blocks,0)||
       !sony_feed_open(&s.feed,DATA,blocks.total))return 4;
    s.fuse=open("/dev/fuse",O_RDWR|O_NONBLOCK|O_CLOEXEC);
    if(s.fuse<0||mkdir(MOUNT,0700))return 5;
    int dir=open(MOUNT,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(dir<0||fstat(dir,&created)||created.st_dev!=music.st_dev)return 6;
    char opts[160];
    snprintf(opts,sizeof(opts),"fd=%d,rootmode=40000,user_id=0,group_id=0,allow_other,default_permissions,max_read=65536",s.fuse);
    if(mount("zx-ss-catalog",MOUNT,"fuse",MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,opts))return 7;
    puts("PARTIAL_MOUNTED initial=65536 total=447151");
    pid_t client=-1,owner=getpid();
    int rc=-1;
    bool unmounted=false;
    uint64_t began=clock_ms(),due=0;
    unsigned target=blocks.total,served=1;
    while(!stop&&clock_ms()-began<16000){
        if(s.initialized&&client<0&&rc<0){
            client=fork();
            if(client<0)break;
            if(!client){
                if(prctl(PR_SET_PDEATHSIG,SIGKILL)||getppid()!=owner)_exit(91);
                alarm(10);
                execl("./index","index",(char *)NULL);_exit(92);
            }
        }
        if(client>0){
            int status;
            pid_t r=waitpid(client,&status,WNOHANG);
            if(r==client){
                rc=WIFEXITED(status)?WEXITSTATUS(status):93;
                client=-1;ss_begin_drain(&s,clock_ms());
            }else if(r<0&&errno!=EINTR)break;
        }
        unsigned h,b;
        if(ss_phase(&s,clock_ms(),&h,&b)==SS_CAN_UNMOUNT){
            if(!umount2(MOUNT,0)){unmounted=true;break;}
            if(errno!=EBUSY&&errno!=EINTR)break;
        }
        struct pollfd p={.fd=s.fuse,.events=POLLIN};
        int k=poll(&p,1,15);
        if(k<0&&errno==EINTR)continue;
        uint64_t now=clock_ms();
        if(k<0||(p.revents&(POLLHUP|POLLERR|POLLNVAL))||(k&&!ss_request(&s,now)))break;
        uint32_t at=(uint32_t)ranges_requested(DATA,blocks.total);
        if(at<blocks.total&&!ranges_has(&blocks,at)){
            if(target!=at){target=at;due=now+140;}
            if(now>=due){if(!publish(input,dest,&blocks,at))break;served++;}
        }
        if(!ss_drain(&s,now))break;
    }
    if(client>0){kill(client,SIGKILL);waitpid(client,NULL,0);}
    if(!unmounted&&umount2(MOUNT,MNT_DETACH))return 8;
    close(s.fuse);sony_feed_close(&s.feed);close(dest);
    printf("PARTIAL_RESULT rc=%d regular_unmount=%d reads=%u partial=%u bytes=%u blocks=%u demands=%llu\n",
        rc,unmounted,reads,partial_reads,bytes,served,(unsigned long long)s.demands);
    if(!unmounted||lstat(MOUNT,&st)||st.st_ino!=created.st_ino||st.st_dev!=created.st_dev||
       !preserve(input,dir))return 9;
    close(dir);close(input);
    puts("PARTIAL_PRESERVED");
    return rc==0&&partial_reads&&served<7?0:10;
}
