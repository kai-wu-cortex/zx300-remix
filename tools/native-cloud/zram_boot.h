/* SPDX-License-Identifier: MIT
 * One optional allocation per boot. Only the model-checked, single-instance
 * launcher calls this. No reset, no swapoff, no physical storage fallback. */
#ifndef ZX300_ZRAM_BOOT_H
#define ZX300_ZRAM_BOOT_H
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>
#include <signal.h>
#include <sys/wait.h>

#ifndef ZX300_ZRAM_TEST
#define ZROOT ""
#define zram_lstat lstat
#endif
#define ZSYS ZROOT "/sys/block/zram0"
#define ZNODE ZROOT "/dev/block/zram0"
#define ZSWAPS ZROOT "/proc/swaps"
#define ZCONFIG ZROOT "/data/rockbox-zx300"
#define ZDISABLE ZCONFIG "/zram.disabled"
#define ZBYTES "536870912"

static bool zram_value(const char *path,const char *expected)
{
    char line[64];
    FILE *f=fopen(path,"r");
    if(!f)return false;
    bool ok=fgets(line,sizeof(line),f)!=NULL;
    if(ok){
        size_t n=strcspn(line,"\n");
        ok=line[n]=='\n' && n==strlen(expected) && !memcmp(line,expected,n);
    }
    fclose(f);
    return ok;
}

static bool zram_node(void)
{
    struct stat st;
    if(zram_lstat(ZNODE,&st) || !S_ISBLK(st.st_mode))return false;
    char id[48];
    snprintf(id,sizeof(id),"%u:%u",major(st.st_rdev),minor(st.st_rdev));
    return zram_value(ZSYS "/dev",id);
}

static bool zram_idle(void)
{
    DIR *dir=opendir(ZSYS "/holders");
    if(!dir)return false;
    struct dirent *e;
    errno=0;
    while((e=readdir(dir))!=NULL)
        if(strcmp(e->d_name,".") && strcmp(e->d_name,".."))break;
    bool idle=!e && !errno;
    closedir(dir);
    return idle;
}

enum zram_state { ZRAM_UNKNOWN, ZRAM_EMPTY, ZRAM_ACTIVE };
static enum zram_state zram_swaps(void)
{
    char line[512],name[256];
    FILE *f=fopen(ZSWAPS,"r");
    if(!f)return ZRAM_UNKNOWN;
    enum zram_state state=ZRAM_UNKNOWN;
    if(fgets(line,sizeof(line),f) && !strncmp(line,"Filename",8) && strstr(line,"Priority")){
        if(!fgets(line,sizeof(line),f))state=feof(f)&&!ferror(f)?ZRAM_EMPTY:ZRAM_UNKNOWN;
        else if(sscanf(line,"%255s",name)==1 && !strcmp(name,ZNODE))state=ZRAM_ACTIVE;
    }
    fclose(f);
    return state;
}

#ifndef ZX300_ZRAM_TEST
/* Device nodes can be published after the UI starts. Retry only
 * observation, never an allocation, format or activation. */
static void zram_wait_nodes(void)
{
    const char *nodes[]={ZCONFIG,ZNODE,ZSYS "/holders",ZSYS "/initstate",ZSYS "/orig_data_size",
                         ZSYS "/disksize",ZSYS "/dev",ZSWAPS};
    for(int attempt=0;attempt<20;attempt++){
        bool ready=true;
        for(size_t i=0;i<sizeof(nodes)/sizeof(*nodes);i++){
            if(access(nodes[i],F_OK)){
                if(errno!=ENOENT)return;
                ready=false;
                break;
            }
        }
        if(ready)return;
        usleep(250000);
    }
}

static bool zram_allocate(void)
{
    int fd=open(ZSYS "/disksize",O_WRONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return false;
    ssize_t n=write(fd,ZBYTES "\n",sizeof(ZBYTES));
    int rc=close(fd);
    return n==(ssize_t)sizeof(ZBYTES) && rc==0;
}

static bool zram_applet(const char *op)
{
    pid_t pid=fork();
    if(pid<0)return false;
    if(!pid){
        signal(SIGALRM,SIG_DFL);
        alarm(5);
        execl("/system/xbin/busybox","busybox",op,ZNODE,(char *)NULL);
        _exit(127);
    }
    int status;
    pid_t done;
    do {done=waitpid(pid,&status,0);} while(done<0 && errno==EINTR);
    return done==pid && WIFEXITED(status) && !WEXITSTATUS(status);
}
#endif

static const char *zram_boot(void)
{
    struct stat st;
    if(lstat(ZCONFIG,&st) || !S_ISDIR(st.st_mode))return "no-config";
    if(!lstat(ZDISABLE,&st) || errno!=ENOENT)return "disabled";
    enum zram_state initial=zram_swaps();
    if(initial==ZRAM_ACTIVE)return "already-active";
    if(initial!=ZRAM_EMPTY || !zram_node() || !zram_idle() ||
       !zram_value(ZSYS "/initstate","0") || !zram_value(ZSYS "/disksize","0") ||
       !zram_value(ZSYS "/orig_data_size","0"))return "in-use-or-unavailable";

    /* An existing instance rejects the initial write. Never format after a
     * failed write, even if the observed size happens to match. */
    if(!zram_allocate() || !zram_value(ZSYS "/disksize",ZBYTES) ||
       !zram_value(ZSYS "/initstate","1") || !zram_value(ZSYS "/orig_data_size","0") ||
       zram_swaps()!=ZRAM_EMPTY || !zram_idle() || !zram_node())return "configure-failed";
    if(!zram_applet("mkswap"))return "mkswap-failed";
    if(!zram_node() || zram_swaps()!=ZRAM_EMPTY || !zram_applet("swapon") ||
       zram_swaps()!=ZRAM_ACTIVE)return "swapon-failed";
    return "enabled-512MiB";
}
#endif
