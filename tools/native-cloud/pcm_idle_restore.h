/* SPDX-License-Identifier: MIT. On the ZX300 low-power PCM, STOP can leave
 * deep idle disabled. Only the owner of a *released* PCM4 may call restore.
 * No other idle mode, global mask or CPU policy is written here. */
#ifndef ZX_PCM_IDLE_RESTORE_H
#define ZX_PCM_IDLE_RESTORE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

#if defined(__linux__) && !defined(ZX_LP_IDLE_TEST)
#include <fcntl.h>
#include <glob.h>
#include <unistd.h>
static bool lp_idle_load(const char *path,char *text,size_t size){
    FILE *file=fopen(path,"r");
    if(!file)return false;
    size_t n=fread(text,1,size,file);
    bool ok=n>0&&n<size&&feof(file)&&!ferror(file)&&!memchr(text,0,n);
    fclose(file);
    if(ok)text[n]=0;
    return ok;
}
static bool lp_idle_enable(void){
    int fd=open("/sys/power/dpidle_state",O_WRONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return false;
    bool ok=write(fd,"1\n",2)==2;
    return close(fd)==0&&ok;
}
#endif

#if defined(__linux__) || defined(ZX_LP_IDLE_TEST)
static inline int lp_idle_read(void){
    char buf[4096];
    const char key[]="dpidle_switch=";
    if(!lp_idle_load("/sys/power/idle_state",buf,sizeof(buf)))return -1;
    const char *p=strstr(buf,key);
    if(!p||(p!=buf&&!strchr(" \t,\n",p[-1])))return -1;
    p+=sizeof(key)-1;
    if((*p!='0'&&*p!='1')||p[1]!=','||!strchr(" \t\r\n",p[2])||strstr(p,key))return -1;
    return *p-'0';
}

static bool lp_idle_check_ports(char *const *paths,size_t count){
    /* Reject incomplete discovery of the six known playback devices, and
     * check every additional card/substream as well. Capture is separate. */
    unsigned seen=0;
    for(size_t i=0;i<count;i++){
        char path[128],state[16];
        int n=snprintf(path,sizeof(path),"%s/status",paths[i]);
        if(n<=0||(size_t)n>=sizeof(path)||!lp_idle_load(path,state,sizeof(state))||
           (strcmp(state,"closed\n")&&strcmp(state,"closed")))return false;
        const char prefix[]="/proc/asound/card0/pcm";
        if(!strncmp(paths[i],prefix,sizeof(prefix)-1)){
            const char *p=paths[i]+sizeof(prefix)-1;
            if(*p>='0'&&*p<='5'&&!strcmp(p+1,"p/sub0"))seen|=1u<<(*p-'0');
        }
    }
    return seen==0x3f;
}
#ifndef ZX_LP_IDLE_TEST
static bool lp_idle_all_closed(void){
    glob_t list={0};
    int result=glob("/proc/asound/card[0-9]*/pcm[0-9]*p/sub[0-9]*",
                    GLOB_ERR|GLOB_NOSORT,NULL,&list);
    bool ok=result==0&&lp_idle_check_ports(list.gl_pathv,list.gl_pathc);
    globfree(&list);
    return ok;
}
#endif

static inline bool lp_idle_restore(int before){
    if(before!=0&&before!=1)return false;
    int current=lp_idle_read();
    if(current==before)return true;
    /* Never disable deep idle ourselves. An unknown state is not a claim. */
    if(before!=1||current!=0||!lp_idle_all_closed())return false;
    current=lp_idle_read();
    if(current!=0)return current==1;
    return lp_idle_enable()&&lp_idle_read()==1;
}
#else
static inline int lp_idle_read(void){return -1;}
static inline bool lp_idle_restore(int before){(void)before;return false;}
#endif
#endif
