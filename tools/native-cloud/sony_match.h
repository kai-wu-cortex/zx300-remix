/* SPDX-License-Identifier: MIT. Linux procfs adapter for sony_match.rs.
 * Only a confirmed, explicit file handoff arms this bounded observation.
 * No audio handle is opened and no path is returned by the signal API. */
#ifndef ZX_SONY_MATCH_H
#define ZX_SONY_MATCH_H
#include <dirent.h>

struct sony_read_point {
    uint64_t time,trigger,incarnation;
    uint32_t tid,pid,fd,pos;
};
extern uint32_t zx_sony_reader_kind(uint32_t,const char *,size_t);
extern uint32_t zx_sony_read_progress(struct sony_read_point *,const struct sony_read_point *,
                                      const char *,size_t,uint32_t,uint32_t);
static struct {
    uint64_t lookup,armed,scanned;
    uint32_t ticket;
    bool direct,balanced,released;
    int jack;
    unsigned pid,hint;
    struct sony_read_point previous;
} sony_reader;

static void sony_forget(void){
    memset(&sony_reader,0,sizeof(sony_reader));
    memset(&sony_target,0,sizeof(sony_target));
}
static bool sony_arm(uint64_t t,const char *requested,const char *current,uint32_t ticket){
    if(!sony_reader.lookup||t<sony_reader.lookup||t-sony_reader.lookup>180000||
       ticket!=sony_reader.ticket||!requested||!current||strcmp(requested,current)||!sony_confirm_target(requested)){
        sony_forget();return false;
    }
    sony_reader.lookup=0;
    sony_reader.armed=t;
    return true;
}

#ifdef __linux__
/* All call sites provide a fixed, positive capacity. Truncation is unknown. */
static size_t sony_read_proc(const char *path,char *data,size_t cap){
    int f=open(path,O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
    if(f<0)return 0;
    ssize_t n=read(f,data,cap);
    close(f);
    return n>0&&(size_t)n<cap?(size_t)n:0;
}
static bool sony_is_player(unsigned pid){
    char path[80],data[512];
    static const char exe[]="/system/vendor/sony/bin/hagodaemon";
    snprintf(path,sizeof(path),"/proc/%u/exe",pid);
    if(readlink(path,data,sizeof(data))!=(ssize_t)(sizeof(exe)-1)||
       memcmp(data,exe,sizeof(exe)-1))return false;
    snprintf(path,sizeof(path),"/proc/%u/cmdline",pid);
    size_t n=sony_read_proc(path,data,sizeof(data));
    return zx_sony_reader_kind(1,data,n)==1;
}
static bool sony_proc_id(const char *name,unsigned *out){
    size_t n=strspn(name,"0123456789");
    if(!n||n>9||name[n])return false;
    *out=(unsigned)strtoul(name,NULL,10);return true;
}
/* Reuse the verified PID. Rediscovery is limited even on malformed firmware. */
static unsigned sony_player_pid(uint64_t t){
    if(sony_reader.scanned&&t>=sony_reader.scanned&&t-sony_reader.scanned<10000)
        return sony_reader.pid&&sony_is_player(sony_reader.pid)?sony_reader.pid:0;
    sony_reader.scanned=t;sony_reader.pid=0;
    DIR *dir=opendir("/proc");
    if(!dir)return 0;
    unsigned found=0,visits=0;
    for(;;){
        errno=0;
        struct dirent *e=readdir(dir);
        if(!e){if(errno)found=0;break;}
        unsigned pid;
        if(!sony_proc_id(e->d_name,&pid)||pid<2)continue;
        if(++visits>384){found=0;break;}
        char path[64],comm[32];
        snprintf(path,sizeof(path),"/proc/%u/comm",pid);
        static const char media[]="MediaStoreServi\n";
        if(sony_read_proc(path,comm,sizeof(comm))==sizeof(media)-1&&
           !memcmp(comm,media,sizeof(media)-1)&&sony_is_player(pid)){
            if(found){found=0;break;}
            found=pid;
        }
    }
    closedir(dir);
    return sony_reader.pid=found;
}

/* Reject duplicates and gapless pre-opening, even if that means missing a
 * valid match. Only descriptors of the one selected service are inspected. */
static bool sony_file_position(struct sony_read_point *p,char *info,size_t *bytes){
    char path[80],link[640];
    snprintf(path,sizeof(path),"/proc/%u/fd",p->pid);
    DIR *dir=opendir(path);
    if(!dir)return false;
    int d=dirfd(dir);
    struct stat generation;
    bool found=false;
    unsigned count=0;
    if(fstat(d,&generation))goto done;
    p->incarnation=generation.st_ino;
    for(;;){
        errno=0;
        struct dirent *e=readdir(dir);
        if(!e){if(errno)found=false;break;}
        if(!strcmp(e->d_name,".")||!strcmp(e->d_name,".."))continue;
        unsigned fd;
        if(++count>128||!sony_proc_id(e->d_name,&fd)){found=false;break;}
        ssize_t n=readlinkat(d,e->d_name,link,sizeof(link));
        if(n<=0||(size_t)n>=sizeof(link)){found=false;break;}
        link[n]=0;
        if(strcmp(link,sony_target.path)){
            if(zx_sony_reader_kind(2,link,(size_t)n)){found=false;break;}
            continue;
        }
        if(found){found=false;break;}
        found=true;p->fd=fd;
    }
    if(found){
        char name[16];
        snprintf(name,sizeof(name),"%u",p->fd);
        snprintf(path,sizeof(path),"/proc/%u/fdinfo/%u",p->pid,p->fd);
        *bytes=sony_read_proc(path,info,512);
        struct stat file;
        ssize_t n=readlinkat(d,name,link,sizeof(link));
        found=*bytes&&n==(ssize_t)strlen(sony_target.path)&&!memcmp(link,sony_target.path,(size_t)n)&&
              !fstatat(d,name,&file,0)&&S_ISREG(file.st_mode)&&file.st_dev==sony_target.file.st_dev&&
              file.st_ino==sony_target.file.st_ino&&file.st_size==sony_target.file.st_size;
    }
done:
    closedir(dir);return found;
}
static bool sony_correlate(uint64_t t,const struct zx_sony_history *pcm,bool playing){
    if(!sony_reader.armed)return false;
    if(t<sony_reader.armed||t-sony_reader.armed>180000){sony_forget();return false;}
    struct sony_read_point p={.time=t,.trigger=pcm->trigger,.tid=pcm->tid};
    char info[512];size_t bytes=0;
    if(pcm->time!=t||!pcm->trigger||!(p.pid=sony_player_pid(t))||
       !sony_file_position(&p,info,&bytes)||!sony_is_player(p.pid)){
        memset(&sony_reader.previous,0,sizeof(sony_reader.previous));return false;
    }
    if(!sony_target_current(sony_target.id)){sony_forget();return false;}
    return zx_sony_read_progress(&sony_reader.previous,&p,info,bytes,
                                 (uint32_t)sony_target.file.st_size,playing)==1;
}
#endif
#endif
