/* SPDX-License-Identifier: MIT
 * Sony 2.02 ZX300A only. Create once at idle on USB power. Activation is
 * a separate pressure-triggered job, which can never allocate a file.
 * Both run in dedicated processes. Never touch a block device.
 */
#ifndef ZX300_VAR_SWAP_H
#define ZX300_VAR_SWAP_H
#include "var_swap_config.h"
#if ZX300_VAR_SWAP
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

#define ZXVS_ROOT "/var"
#define ZXVS_DISABLED ".zx300-remix-swap.disabled"
#define ZXVS_GATE ".zx300-remix-swap.opt-in"
#define ZXVS_OPT "ZX300A-VAR-SWAP-16MiB-v1\n"
#define ZXVS_DIR ".zx300-remix-swap-v1"
#define ZXVS_FILE "swapfile"
#define ZXVS_COMMIT "complete"
#define ZXVS_TARGET ZXVS_ROOT "/" ZXVS_DIR "/" ZXVS_FILE
enum { ZXVS_PAGE=4096, ZXVS_SIZE=16*1024*1024, ZXVS_KEEP=48*1024*1024,
       ZXVS_PAGES=ZXVS_SIZE/ZXVS_PAGE, ZXVS_CHUNK=32768 };
enum { ZXVS_DENIED=-1, ZXVS_INCOMPLETE=-2, ZXVS_BUSY=-3, ZXVS_FAILED=-4,
       ZXVS_UNCONFIRMED=-5 };
enum zxvs_task {ZXVS_WAIT, ZXVS_PREPARE, ZXVS_ACTIVATE};
struct zxvs_schedule {
    uint64_t idle_since, retry_after;
    bool preparation_done, settled;
};
/* All timestamps are monotonic milliseconds. Never turn a pressure request
 * into a write of 16 MiB. Slow filesystem checks run in the child only. */
static inline enum zxvs_task zxvs_next(struct zxvs_schedule *s,uint64_t now,
                                       bool idle,bool active,bool request){
    if(s->settled)return ZXVS_WAIT;
    if(active||!idle){
        s->idle_since=0;
        return active&&request?ZXVS_ACTIVATE:ZXVS_WAIT;
    }
    if(s->preparation_done||now<s->retry_after)return ZXVS_WAIT;
    if(!s->idle_since||now<s->idle_since)s->idle_since=now;
    if(now-s->idle_since<30000)return ZXVS_WAIT;
    s->idle_since=0;
    s->retry_after=now+300000;
    return ZXVS_PREPARE;
}
static inline void zxvs_completed(struct zxvs_schedule *s,enum zxvs_task task,int rc){
    if(task==ZXVS_PREPARE){
        /* Retry only a preflight refusal. Partial preparation is evidence. */
        s->preparation_done=rc!=ZXVS_DENIED;
    }else if(task==ZXVS_ACTIVATE){
        /* Never retry an interrupted, failed or ambiguous swapon. */
        s->settled=rc==0||rc<=ZXVS_FAILED;
    }
}
struct zxvs_job { int root, gate, dir, file; };
struct zxvs_file {
    uint64_t device, inode, bytes, blocks;
    unsigned mode, owner, group, links;
    bool regular, contiguous_data;
};

static bool zxvs_model(const char *line){
    static const char prefix[]="icx_pm_helper.icx_modelid=";
    static const char exact[]="icx_pm_helper.icx_modelid=0x23000004";
    bool seen=false;
    for(const char *p=line; *p; ){
        p+=strspn(p," \t\r\n");
        size_t n=strcspn(p," \t\r\n");
        if(n>=sizeof(prefix)-1&&!memcmp(p,prefix,sizeof(prefix)-1)){
            if(seen||n!=sizeof(exact)-1||memcmp(p,exact,sizeof(exact)-1))return false;
            seen=true;
        }
        p+=n;
    }
    return seen;
}

static bool zxvs_mount_line(const char *line,bool *found){
    char dev[128],path[256],type[24],opts[256];
    if(sscanf(line,"%127s %255s %23s %255s",dev,path,type,opts)!=4)return false;
    if(!strncmp(path,ZXVS_ROOT "/" ZXVS_DIR,sizeof(ZXVS_ROOT "/" ZXVS_DIR)-1)||
       !strcmp(path,ZXVS_ROOT "/" ZXVS_GATE)||
       !strcmp(path,ZXVS_ROOT "/" ZXVS_DISABLED))return false;
    if(strcmp(path,ZXVS_ROOT))return true;
    if(*found||strcmp(dev,"/emmc@var")||strcmp(type,"ext4")||
       (strcmp(opts,"rw")&&strncmp(opts,"rw,",3)))return false;
    *found=true;
    return true;
}

static bool zxvs_has_space(uint64_t blocks,unsigned unit,bool preparing){
    return unit==ZXVS_PAGE && blocks>=(ZXVS_KEEP+(preparing?ZXVS_SIZE+1024*1024:0))/ZXVS_PAGE;
}

static bool zxvs_idle_power(int usb,int battery,unsigned long free_kib,unsigned closed){
    return usb==1&&battery>=50&&battery<=100&&free_kib>=24*1024&&closed==6;
}

static bool zxvs_swaps(const char *data,bool expect_active){
    char a[32],b[32],c[32],d[32],e[32],extra;
    const char *line=strchr(data,'\n');
    if(!line||line-data>=160)return false;
    char title[160];
    memcpy(title,data,(size_t)(line-data));title[line-data]=0;
    if(sscanf(title,"%31s %31s %31s %31s %31s %c",a,b,c,d,e,&extra)!=5 ||
       strcmp(a,"Filename")||strcmp(b,"Type")||strcmp(c,"Size")||
       strcmp(d,"Used")||strcmp(e,"Priority"))return false;
    if(!expect_active)return line[1]==0;
    char name[128],kind[16];unsigned size,used;int priority;
    return sscanf(line+1,"%127s %15s %u %u %d %c",name,kind,&size,&used,&priority,&extra)==5 &&
           !strcmp(name,ZXVS_TARGET)&&!strcmp(kind,"file")&&size==(ZXVS_PAGES-1)*4u&&used<=size;
}

static bool zxvs_owned(const struct zxvs_file *f){
    return f->regular&&f->contiguous_data&&f->device&&f->inode&&f->bytes==ZXVS_SIZE&&
           f->blocks>=ZXVS_SIZE/512&&f->mode==0600&&!f->owner&&!f->group&&f->links==1;
}

/* Sony 3.10.26 include/linux/swap.h union swap_header, little endian.
 * Page zero is reserved. The 4095 payload pages can legitimately change.
 * Bind the unused bootbits to this file and compare the whole header to
 * a fresh reconstruction using the private, create-last UUID record. */
static bool zxvs_header(unsigned char page[ZXVS_PAGE],const struct zxvs_file *file,
                        const unsigned char nonce[16]){
    if(!zxvs_owned(file)||(nonce[6]>>4)!=4||(nonce[8]&0xc0)!=0x80)return false;
    memset(page,0,ZXVS_PAGE);
    int len=snprintf((char *)page,128,"ZX300A-var-swap-v1:%llu:%llu\n",
                     (unsigned long long)file->device,(unsigned long long)file->inode);
    if(len<=0||len>=128)return false;
    page[1024]=1;
    page[1028]=(ZXVS_PAGES-1)&255;
    page[1029]=(ZXVS_PAGES-1)>>8;
    memcpy(page+1036,nonce,16);
    memcpy(page+1052,"ZX300A-Remix",12);
    memcpy(page+ZXVS_PAGE-10,"SWAPSPACE2",10);
    return true;
}

#ifdef ZX300_VAR_SWAP_SIMULATION
/* Only the test translation unit supplies these. All system mutation and
 * real /proc reads below are excluded from a simulated binary. */
static bool zxvs_begin(struct zxvs_job *);
static bool zxvs_preflight(void);
static bool zxvs_current(struct zxvs_job *,bool);
static bool zxvs_open_files(struct zxvs_job *,unsigned char *);
static bool zxvs_probe(struct zxvs_job *,struct zxvs_file *,unsigned char *);
static bool zxvs_create(struct zxvs_job *,unsigned char *,struct zxvs_file *);
static bool zxvs_write_header(struct zxvs_job *,const unsigned char *);
static bool zxvs_mark(struct zxvs_job *,const unsigned char *);
static bool zxvs_enable(struct zxvs_job *);
static bool zxvs_readback(void);
static void zxvs_end(struct zxvs_job *);
#else
#if !defined(__linux__)
#error "var swap requires Linux"
#endif
#include <fcntl.h>
#include <errno.h>
#include <dirent.h>
#include <sys/file.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <unistd.h>
#ifndef ZX300_VAR_SWAP_PROVISION
#include <sys/swap.h>
#endif

#define ZXVS_READ (O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK)
#define ZXVS_DIRECTORY (ZXVS_READ|O_DIRECTORY)
#define ZXVS_NEW (O_RDWR|O_CLOEXEC|O_NOFOLLOW|O_CREAT|O_EXCL)

static bool zxvs_same(int parent,const char *name,int fd){
    struct stat a,b;
    return !fstatat(parent,name,&a,AT_SYMLINK_NOFOLLOW)&&!fstat(fd,&b)&&
           a.st_dev==b.st_dev&&a.st_ino==b.st_ino;
}
static bool zxvs_private(int fd,int root,mode_t mode,off_t length){
    struct stat st,var;
    if(fstat(fd,&st)||fstat(root,&var)||st.st_uid||st.st_gid||
       st.st_dev!=var.st_dev||(st.st_mode&07777)!=mode)return false;
    return mode==0700?S_ISDIR(st.st_mode):
           S_ISREG(st.st_mode)&&st.st_nlink==1&&st.st_size==length;
}
/* Reject device nodes and other special files even before opening a path.
 * The parent is root-owned and not writable by other users. Recheck both
 * the pinned descriptor and its name before returning it to the caller. */
static int zxvs_open_private(int parent,const char *name,int root,off_t length){
    struct stat st;
    if(fstatat(parent,name,&st,AT_SYMLINK_NOFOLLOW)||!S_ISREG(st.st_mode))return -1;
    int fd=openat(parent,name,ZXVS_READ);
    if(fd>=0&&(!zxvs_private(fd,root,0600,length)||!zxvs_same(parent,name,fd))){
        close(fd);
        return -1;
    }
    return fd;
}
static bool zxvs_read(const char *path,char *buf,size_t cap){
    int fd=open(path,ZXVS_READ);
    if(fd<0)return false;
    ssize_t n=read(fd,buf,cap);
    char c;
    bool ok=n>=0&&(size_t)n<cap&&!memchr(buf,0,(size_t)n)&&read(fd,&c,1)==0;
    if(ok)buf[n]=0;
    close(fd);
    return ok;
}
static bool zxvs_mount(int fd,bool preparing){
    struct stat var,dev;
    struct statfs fs;
    char buf[640];
    static const char block[]="/dev/block/mmcblk0p23";
    if(fstat(fd,&var)||!S_ISDIR(var.st_mode)||var.st_uid||var.st_gid||
       (var.st_mode&07777)!=0755||!zxvs_same(AT_FDCWD,ZXVS_ROOT,fd)||
       readlink("/emmc@var",buf,sizeof(buf))!=(ssize_t)sizeof(block)-1||
       memcmp(buf,block,sizeof(block)-1)||lstat(block,&dev)||!S_ISBLK(dev.st_mode)||
       dev.st_rdev!=var.st_dev||fstatfs(fd,&fs)||fs.f_type!=0xef53||
       !zxvs_has_space(fs.f_bavail,fs.f_bsize,preparing))return false;
    FILE *fp=fopen("/proc/self/mounts","r");
    if(!fp)return false;
    bool found=false,ok=true;
    for(unsigned i=0;fgets(buf,sizeof(buf),fp);i++){
        if(i>=256||!strchr(buf,'\n')||!zxvs_mount_line(buf,&found)){ok=false;break;}
    }
    ok=ok&&found&&feof(fp)&&!ferror(fp);
    fclose(fp);
    return ok;
}
static bool zxvs_usb_idle(void){
    /* The gadget can expose fewer than eight LUNs. Require the internal
     * one, and reject any unreadable or nonempty file on every other LUN. */
    static const char root[]="/sys/class/android_usb/android0/f_mass_storage";
    DIR *d=opendir(root);
    if(!d)return false;
    bool internal=false,ok=false;
    for(;;){
        errno=0;
        struct dirent *e=readdir(d);
        if(!e){ok=!errno&&internal;break;}
        if(strncmp(e->d_name,"lun",3))continue;
        const char *suffix=e->d_name+3;
        if(suffix[strspn(suffix,"0123456789")])break;
        if(!*suffix)internal=true;
        char path[112],text[8];
        int n=snprintf(path,sizeof(path),"%s/%s/file",root,e->d_name);
        if(n<=0||n>=(int)sizeof(path)||!zxvs_read(path,text,sizeof(text))||
           text[strspn(text,"\r\n")])break;
    }
    closedir(d);
    return ok;
}
static bool zxvs_preflight(void){
    char value[96],trailing;
    int battery;
    if(!zxvs_read("/sys/class/power_supply/usb/online",value,sizeof(value))||
       strcmp(value,"1\n")||!zxvs_read("/sys/class/power_supply/battery/capacity",value,sizeof(value))||
       sscanf(value,"%d %c",&battery,&trailing)!=1)return false;
    unsigned closed=0;
    for(int i=0;i<6;i++){
        char path[88];
        snprintf(path,sizeof(path),"/proc/asound/card0/pcm%dp/sub0/status",i);
        if(zxvs_read(path,value,sizeof(value))&&!strcmp(value,"closed\n"))closed++;
    }
    FILE *info=fopen("/proc/meminfo","r");
    if(!info)return false;
    unsigned long kib=0;
    char unit[8];
    bool ok=fgets(value,sizeof(value),info)&&!strncmp(value,"MemTotal:",9)&&
            fgets(value,sizeof(value),info)&&sscanf(value,"MemFree: %lu %7s %c",&kib,unit,&trailing)==2&&
            !strcmp(unit,"kB")&&zxvs_idle_power(1,battery,kib,closed);
    fclose(info);
    return ok;
}
static bool zxvs_missing(int root,const char *name){
    struct stat st;
    return fstatat(root,name,&st,AT_SYMLINK_NOFOLLOW)<0&&errno==ENOENT;
}
static bool zxvs_allowed(struct zxvs_job *j){
    if(!zxvs_missing(j->root,ZXVS_DISABLED))return false;
    /* A legacy consent file, if present, must still be intact. Missing
     * consent is allowed only for the default launcher, not the manual tool. */
#ifndef ZX300_VAR_SWAP_PROVISION
    if(j->gate<0)return zxvs_missing(j->root,ZXVS_GATE);
#endif
    char buf[sizeof(ZXVS_OPT)];
    return j->gate>=0&&zxvs_same(j->root,ZXVS_GATE,j->gate)&&
           zxvs_private(j->gate,j->root,0600,sizeof(ZXVS_OPT)-1)&&
           pread(j->gate,buf,sizeof(ZXVS_OPT),0)==(ssize_t)sizeof(ZXVS_OPT)-1&&
           !memcmp(buf,ZXVS_OPT,sizeof(ZXVS_OPT)-1);
}
static bool zxvs_current(struct zxvs_job *j,bool preparing){
    char buf[4096];
    return zxvs_mount(j->root,preparing)&&zxvs_allowed(j)&&zxvs_usb_idle()&&
           zxvs_read("/proc/swaps",buf,sizeof(buf))&&zxvs_swaps(buf,false);
}
static bool zxvs_begin(struct zxvs_job *j){
    char cmd[4096];
    if(geteuid()||getegid()||sysconf(_SC_PAGESIZE)!=ZXVS_PAGE||
       !zxvs_read("/proc/cmdline",cmd,sizeof(cmd))||!zxvs_model(cmd)||
       setpriority(PRIO_PROCESS,0,19))return false;
#ifdef SYS_ioprio_set
    /* IOPRIO_WHO_PROCESS, current child, idle class. */
    if(syscall(SYS_ioprio_set,1,0,3<<13))return false;
#endif
    j->root=open(ZXVS_ROOT,ZXVS_DIRECTORY);
    if(j->root<0||!zxvs_mount(j->root,false)||flock(j->root,LOCK_EX|LOCK_NB)||
       !zxvs_missing(j->root,ZXVS_DISABLED))return false;
#ifndef ZX300_VAR_SWAP_PROVISION
    if(zxvs_missing(j->root,ZXVS_GATE))return true;
#endif
    j->gate=zxvs_open_private(j->root,ZXVS_GATE,j->root,sizeof(ZXVS_OPT)-1);
    return j->gate>=0&&!flock(j->gate,LOCK_EX|LOCK_NB);
}
static void zxvs_end(struct zxvs_job *j){
    if(j->file>=0)close(j->file);
    if(j->dir>=0)close(j->dir);
    if(j->gate>=0)close(j->gate);
    if(j->root>=0)close(j->root);
}
static bool zxvs_bound(struct zxvs_job *j){
    return zxvs_same(j->root,ZXVS_DIR,j->dir)&&zxvs_private(j->dir,j->root,0700,0)&&
           zxvs_same(j->dir,ZXVS_FILE,j->file);
}
static bool zxvs_stat(struct zxvs_job *j,struct zxvs_file *file){
    struct stat f;
    if(!zxvs_bound(j)||!zxvs_private(j->file,j->root,0600,ZXVS_SIZE)||fstat(j->file,&f))return false;
    *file=(struct zxvs_file){f.st_dev,f.st_ino,f.st_size,f.st_blocks,f.st_mode&07777,
                             f.st_uid,f.st_gid,f.st_nlink,S_ISREG(f.st_mode),
                             lseek(j->file,0,SEEK_HOLE)==ZXVS_SIZE};
    return zxvs_owned(file);
}
static bool zxvs_probe(struct zxvs_job *j,struct zxvs_file *file,unsigned char *page){
    return zxvs_stat(j,file)&&pread(j->file,page,ZXVS_PAGE,0)==ZXVS_PAGE;
}
static bool zxvs_create(struct zxvs_job *j,unsigned char *nonce,struct zxvs_file *file){
    int random=open("/dev/urandom",ZXVS_READ);
    if(random<0)return false;
    ssize_t n=read(random,nonce,16);
    close(random);
    if(n!=16)return false;
    nonce[6]=(nonce[6]&15)|0x40;
    nonce[8]=(nonce[8]&63)|0x80;
    /* An existing directory is never reused, including incomplete attempts. */
    if(mkdirat(j->root,ZXVS_DIR,0700)||fsync(j->root))return false;
    j->dir=openat(j->root,ZXVS_DIR,ZXVS_DIRECTORY);
    if(j->dir<0||!zxvs_private(j->dir,j->root,0700,0))return false;
    j->file=openat(j->dir,ZXVS_FILE,ZXVS_NEW,0600);
    if(j->file<0||!zxvs_bound(j)||!zxvs_private(j->file,j->root,0600,0))return false;
    static const unsigned char zeros[ZXVS_CHUNK]={0};
    for(int n=0;n<ZXVS_SIZE/ZXVS_CHUNK;n++){
        if(write(j->file,zeros,sizeof(zeros))!=(ssize_t)sizeof(zeros))return false;
        if(n%8==7){
            if(fdatasync(j->file))return false;
            (void)posix_fadvise(j->file,n*ZXVS_CHUNK-7*ZXVS_CHUNK,
                                ZXVS_CHUNK*8,POSIX_FADV_DONTNEED);
        }
    }
    return !fsync(j->file)&&zxvs_stat(j,file);
}
static bool zxvs_write_header(struct zxvs_job *j,const unsigned char *page){
    return pwrite(j->file,page,ZXVS_PAGE,0)==ZXVS_PAGE&&!fsync(j->file)&&!fsync(j->dir);
}
static bool zxvs_mark(struct zxvs_job *j,const unsigned char *nonce){
    if(!zxvs_bound(j))return false;
    int marker=openat(j->dir,ZXVS_COMMIT,ZXVS_NEW,0600);
    if(marker<0)return false;
    bool ok=write(marker,nonce,16)==16&&zxvs_private(marker,j->root,0600,16)&&
            !fsync(marker)&&!fsync(j->dir);
    close(marker);
    return ok;
}
#ifndef ZX300_VAR_SWAP_PROVISION
static bool zxvs_open_files(struct zxvs_job *j,unsigned char *nonce){
    j->dir=openat(j->root,ZXVS_DIR,ZXVS_DIRECTORY);
    if(j->dir<0||!zxvs_private(j->dir,j->root,0700,0))return false;
    int marker=zxvs_open_private(j->dir,ZXVS_COMMIT,j->root,16);
    if(marker<0)return false;
    bool ok=read(marker,nonce,16)==16;
    close(marker);
    if(!ok)return false;
    j->file=zxvs_open_private(j->dir,ZXVS_FILE,j->root,ZXVS_SIZE);
    return j->file>=0&&!flock(j->file,LOCK_EX|LOCK_NB);
}
static bool zxvs_enable(struct zxvs_job *j){
    /* Linux 3.10 opens the procfd reference to this exact pinned inode.
     * Flags 0 neither requests discard nor overrides default priority. */
    char path[48];
    snprintf(path,sizeof(path),"/proc/self/fd/%d",j->file);
    return zxvs_bound(j)&&!swapon(path,0);
}
static bool zxvs_readback(void){
    char buf[4096];
    return zxvs_read("/proc/swaps",buf,sizeof(buf))&&zxvs_swaps(buf,true);
}
#endif
#endif

static bool zxvs_verify(struct zxvs_job *j,const unsigned char *nonce){
    struct zxvs_file file;
    unsigned char actual[ZXVS_PAGE],expected[ZXVS_PAGE];
    return zxvs_probe(j,&file,actual)&&zxvs_header(expected,&file,nonce)&&
           !memcmp(actual,expected,ZXVS_PAGE);
}

static inline int zx_var_swap_prepare(void){
    struct zxvs_job j={-1,-1,-1,-1};
    struct zxvs_file file;
    unsigned char nonce[16],header[ZXVS_PAGE];
    int result=ZXVS_DENIED;
    if(zxvs_begin(&j)&&zxvs_current(&j,true)&&zxvs_preflight()){
        result=ZXVS_INCOMPLETE;
        if(zxvs_create(&j,nonce,&file)&&zxvs_header(header,&file,nonce)&&
           zxvs_write_header(&j,header)&&zxvs_verify(&j,nonce)&&
           zxvs_current(&j,false)&&zxvs_mark(&j,nonce))result=0;
    }
    zxvs_end(&j);
    return result;
}

#if !defined(ZX300_VAR_SWAP_PROVISION) || defined(ZX300_VAR_SWAP_SIMULATION)
static int zx_var_swap_activate(void){
    struct zxvs_job j={-1,-1,-1,-1};
    unsigned char nonce[16];
    int result=ZXVS_DENIED;
    if(zxvs_begin(&j)&&zxvs_current(&j,false)){
        result=ZXVS_INCOMPLETE;
        if(zxvs_open_files(&j,nonce)&&zxvs_verify(&j,nonce)){
            result=ZXVS_BUSY;
            if(zxvs_current(&j,false)){
                result=ZXVS_FAILED;
                if(zxvs_enable(&j))result=zxvs_readback()?0:ZXVS_UNCONFIRMED;
            }
        }
    }
    zxvs_end(&j);
    return result;
}
#endif
#endif
#endif
