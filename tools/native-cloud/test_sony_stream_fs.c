/* SPDX-License-Identifier: MIT. Standalone, finite, synthetic test only.
 * No access to the music library, PCM devices or playback controls. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <time.h>
#include <sys/mount.h>
#include <sys/statfs.h>
#include <sys/wait.h>
#include <sys/prctl.h>
#include <sys/mman.h>
#define SONY_FEED_ROOT "/tmp/zx-ss-probe-" SS_PROBE_SUFFIX
#define DATA SONY_FEED_ROOT "/stream-123-456.mp3"
#define MOUNT SONY_FEED_ROOT "/view"
#include "sony_stream_fs.h"

static volatile sig_atomic_t stop;
static void halted(int sig){(void)sig;stop=1;}
static uint64_t tick(void){
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
#include "test_sony_publish.h"
static int verify(int fd,int input,uint32_t offset,uint32_t len){
    unsigned char a[16384],b[16384];
    while(len){
        uint32_t n=len>sizeof(a)?sizeof(a):len;
        if(pread(input,a,n,offset)!=(ssize_t)n||pread(fd,b,n,offset)!=(ssize_t)n||
           memcmp(a,b,n))return 1;
        offset+=n;len-=n;
    }
    return 0;
}
static int consumer(int input,const char *name,uint32_t total){
    struct stat st;
    char path[180];snprintf(path,sizeof(path),MOUNT "/%s",name);
    DIR *d=opendir(MOUNT);
    if(!d)return 11;
    unsigned found=0;
    for(struct dirent *e;(e=readdir(d));)if(!strcmp(e->d_name,name))found++;
    closedir(d);
    if(found!=1||stat(path,&st)||st.st_size!=total)return 12;
    int one=open(path,O_RDONLY),two=open(path,O_RDONLY);
    if(one<0||two<0)return 13;
    if(verify(one,input,0,16384))return 14;
    if(verify(two,input,total-4096,4096))return 15;
    if(verify(one,input,STREAM_BLOCK-100,12000))return 16;
    if(verify(two,input,0,total))return 17;
    /* The server begins draining while satisfying the last missing block.
     * Neither a third open nor a premature teardown of the first two is OK. */
    int late=open(path,O_RDONLY);
    if(late>=0){close(late);return 20;}
    if(errno!=ESHUTDOWN)return 21;
    char b;
    if(pread(one,&b,1,total)!=0||lseek(two,-1,SEEK_END)!=(off_t)total-1)return 18;
    void *map=mmap(NULL,4096,PROT_READ,MAP_PRIVATE,one,0);
    if(map==MAP_FAILED||pread(input,&b,1,0)!=1||*(char *)map!=b)return 19;
    munmap(map,4096);close(two);close(one);return 0;
}
int main(int argc,char **argv){
    if(argc!=2||(strcmp(argv[1],"mp3")&&strcmp(argv[1],"flac")))return 2;
    struct stat st;
    struct statfs fs;
    if(geteuid()!=0||lstat(SONY_FEED_ROOT,&st)||!S_ISDIR(st.st_mode)||st.st_uid||
       (st.st_mode&0777)!=0700||statfs(SONY_FEED_ROOT,&fs)||fs.f_type!=0x01021994||
       strlen(SS_PROBE_SUFFIX)!=12||strspn(SS_PROBE_SUFFIX,"0123456789abcdef")!=12)return 3;
    static struct ss_stream stream;
    const bool flac=!strcmp(argv[1],"flac");
    stream.name=flac?"test.flac":"test.mp3";
    int src=sony_feed_ro(flac?SONY_FEED_ROOT "/input.flac":SONY_FEED_ROOT "/input.mp3");
    if(src<0||fstat(src,&st)||st.st_size<3*STREAM_BLOCK||st.st_size>1024*1024)return 4;
    struct stream_ranges m;
    if(!ranges_init(&m,st.st_size))return 5;
    umask(077);
    int dest=open(DATA,O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(dest<0)return 6;
    int result=7,status=-1;
    bool created=false,mounted=false,opened=false;
    pid_t reader=-1;
    stream.fuse=-1;
    signal(SIGTERM,halted);signal(SIGINT,halted);signal(SIGHUP,halted);
    if(!publish(src,dest,&m,0)||!sony_feed_open(&stream.feed,DATA,m.total))goto done;
    opened=true;
    if(mkdir(MOUNT,0700))goto done;
    created=true;
    stream.fuse=open("/dev/fuse",O_RDWR|O_CLOEXEC|O_NONBLOCK);
    if(stream.fuse<0)goto done;
    char opts[150];
    snprintf(opts,sizeof(opts),"fd=%d,rootmode=40000,user_id=0,group_id=0,default_permissions,max_read=65536",stream.fuse);
    if(mount("zx-ss-probe",MOUNT,"fuse",MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,opts)){
        perror("mount");goto done;
    }
    mounted=true;
    uint64_t start=tick(),due=0;
    uint32_t request=m.total;
    reader=fork();
    if(!reader){
        signal(SIGTERM,SIG_DFL);
        prctl(PR_SET_PDEATHSIG,SIGTERM);alarm(12);
        close(stream.fuse);close(dest);close(stream.feed.fd);
        _exit(consumer(src,stream.name,m.total));
    }
    if(reader<0)goto done;
    while(!stop&&tick()-start<10000){
        if(reader>0){
            int code;
            pid_t ended=waitpid(reader,&code,WNOHANG);
            if(ended==reader){
                reader=-1;
                if(WIFEXITED(code))status=WEXITSTATUS(code);
                if(status)break;
            }
            if(ended<0&&errno!=EINTR)break;
        }
        if(!status){
            unsigned handles,pending;
            if(ss_phase(&stream,tick(),&handles,&pending)==SS_CAN_UNMOUNT){
                if(!umount2(MOUNT,0)){mounted=false;break;}
                if(errno!=EBUSY&&errno!=EINTR)break;
            }
        }
        struct pollfd p={.fd=stream.fuse,.events=POLLIN};
        int ready=poll(&p,1,20);
        if(ready<0&&errno==EINTR)continue;
        if(ready<0||p.revents&(POLLHUP|POLLERR|POLLNVAL))break;
        uint64_t now=tick();
        if(ready>0&&!ss_request(&stream,now))break;
        /* Delay each requested block, including the tail. No data is written
         * before the real ZXR1 mailbox indicates demand from the reader. */
        uint32_t target=(uint32_t)ranges_requested(DATA,m.total);
        if(target<m.total&&!ranges_has(&m,target)){
            if(target!=request){request=target;due=now+125;}
            if(now>=due){
                if(!publish(src,dest,&m,target))break;
                if(ranges_end(&m,0)==m.total){
                    unsigned handles,pending;
                    ss_begin_drain(&stream,now);
                    if(ss_phase(&stream,now,&handles,&pending)!=SS_WAIT_RELEASE||
                       handles<2||!pending)break;
                }
            }
        }
        if(!ss_drain(&stream,now))break;
    }
    printf("kind=%s size=%u initial=%u reader=%d opens=%llu reads=%llu partial_reads=%llu waits=%llu demands=%llu ms=%llu\n",
        argv[1],m.total,STREAM_BLOCK,status,(unsigned long long)stream.next_handle,(unsigned long long)stream.blocks,
        (unsigned long long)stream.live_blocks,(unsigned long long)stream.stalls,
        (unsigned long long)stream.demands,(unsigned long long)(tick()-start));
    if(!status&&!mounted&&stream.next_handle==2&&stream.live_blocks&&stream.stalls&&
       stream.demands&&stream.feed.verified)result=0;
done:
    if(stream.fuse>=0)close(stream.fuse);
    if(reader>0){kill(reader,SIGTERM);waitpid(reader,NULL,0);}
    if(mounted&&umount2(MOUNT,MNT_DETACH)){perror("unmount");result=8;}
    if(created&&rmdir(MOUNT))result=9;
    if(opened)sony_feed_close(&stream.feed);
    close(dest);close(src);
    if(unlink(DATA))result=10;
    if(unlink(DATA ".state")&&errno!=ENOENT)result=10;
    if(unlink(DATA ".ranges")&&errno!=ENOENT)result=10;
    if(unlink(DATA ".request")&&errno!=ENOENT)result=10;
    if(!result)puts("SS_FUSE_BYTES_OK");
    return result;
}
