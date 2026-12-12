/* SPDX-License-Identifier: MIT
 * The decoder still takes a private offline/<id>.mp3 key. A second line
 * in its private .state identifies completed audio in the Walkman library.
 * A single progress line is the original private cache format. */
#ifndef ZX_MUSIC_LIBRARY_H
#define ZX_MUSIC_LIBRARY_H
#include "quality.h"
#define LIBRARY_DIR NETEASE_MUSIC_ROOT "/NetEase"
#define LIBRARY_NAME_SIZE 240

static bool library_directory(const char *path,bool create){
    struct stat st;
    if(create&&mkdir(path,0700)&&errno!=EEXIST)return false;
    return !lstat(path,&st)&&S_ISDIR(st.st_mode);
}
static bool library_dirs(bool create){
    return library_directory(NETEASE_MUSIC_ROOT,create)&&library_directory(LIBRARY_DIR,create);
}
static bool library_safe_name(const char *name){
    if(!*name||*name=='.'||strlen(name)>=LIBRARY_NAME_SIZE||strpbrk(name,"/\\:*?\"<>|"))return false;
    for(const unsigned char *p=(const unsigned char*)name;*p;p++)if(*p<32||*p==127)return false;
    const char *ext=strrchr(name,'.');
    return ext&&(!strcmp(ext,".flac")||!strcmp(ext,".mp3"));
}
/* New records keep technical IDs inside the audio. Require the exact
 * first private field so a forged path cannot target an unrelated song. */
static bool library_marked(int fd,const char *id){
    unsigned char buf[104];size_t n=strlen(id);
    ssize_t got=pread(fd,buf,sizeof(buf),0);
    if(got>=32+(ssize_t)n&&!memcmp(buf,"ID3\3\0\0",6))
        return !memcmp(buf+10,"PRIV\0\0\0",7)&&buf[17]==12+n&&!buf[18]&&!buf[19]&&
               !memcmp(buf+20,"zx300-remix",12)&&!memcmp(buf+32,id,n);
    return got>=80+(ssize_t)n&&!memcmp(buf,"fLaC\0\0\0\42",8)&&(buf[42]&127)==4&&
           !memcmp(buf+46,"\13\0\0\0ZX300 Remix",15)&&buf[65]==11+n&&!buf[66]&&!buf[67]&&!buf[68]&&
           !memcmp(buf+69,"NETEASE_ID=",11)&&!memcmp(buf+80,id,n);
}
static bool library_name_valid(const char *name,const char *id){
    if(!library_safe_name(name))return false;
    const char *tag=strrchr(name,'[');
    if(!tag||tag==name||tag[-1]!=' '||strncmp(tag+1,id,strlen(id)))return false;
    const char *q=tag+1+strlen(id);
    if(*q++!='-')return false;
    size_t n=strspn(q,"abcdefghijklmnopqrstuvwxyz");
    char quality[20];
    if(!n||n>=sizeof(quality))return false;
    memcpy(quality,q,n);quality[n]=0;
    if(!cloud_quality_valid(quality))return false;
    q+=n;
    if(*q=='-'){
        n=strspn(++q,"0123456789");
        if(!n||n>3)return false;
        q+=n;
    }
    return !strcmp(q,"].flac")||!strcmp(q,"].mp3");
}
static int library_resolve(const char *key,char *resolved,size_t capacity){
    const size_t prefix=sizeof(OFFLINE "/")-1;
    if(strncmp(key,OFFLINE "/",prefix))return -1;
    const char *base=key+prefix;
    size_t n=strspn(base,"0123456789");
    if(!n||n>18||strcmp(base+n,".mp3")||!library_directory(OFFLINE,false))return -1;
    char id[19],path[540],data[320];
    memcpy(id,base,n);id[n]=0;
    snprintf(path,sizeof(path),"%s.state",key);
    int flags=O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK;
    int f=open(path,flags);if(f<0)return -1;
    struct stat st;
    bool valid=!fstat(f,&st)&&S_ISREG(st.st_mode)&&st.st_size>0&&st.st_size<(off_t)sizeof(data);
    ssize_t bytes=valid?read(f,data,sizeof(data)-1):-1;
    close(f);
    if(bytes<=0||bytes!=st.st_size||memchr(data,0,bytes))return -1;
    data[bytes]=0;
    char *name=strchr(data,'\n');
    if(name)*name++=0;
    unsigned long got,total;
    int status;char extra;
    if(sscanf(data,"%9lu %9lu %d%c",&got,&total,&status,&extra)!=3||
       status!=1||!got||got!=total||total>CLOUD_AUDIO_MAX)return -1;
    bool tagged=false;
    if(name&&*name){
        size_t len=strlen(name);
        if(name[len-1]!='\n')return -1;
        name[len-1]=0;
        char *version=strchr(name,'\n');
        if(version){
            if(strcmp(version,"\nRX2"))return -1;
            *version=0;tagged=true;
        }
        if(!(tagged?library_safe_name(name):library_name_valid(name,id))||!library_dirs(false))return -1;
        snprintf(path,sizeof(path),LIBRARY_DIR "/%s",name);
    }else snprintf(path,sizeof(path),"%s",key);
    f=open(path,flags);
    if(f>=0&&(fstat(f,&st)||!S_ISREG(st.st_mode)||st.st_size!=(off_t)total||(tagged&&!library_marked(f,id)))){
        close(f);return -1;
    }
    if(f>=0&&resolved){
        if(strlen(path)>=capacity){close(f);return -1;}
        memcpy(resolved,path,strlen(path)+1);
    }
    return f;
}
static int library_open(const char *key){return library_resolve(key,NULL,0);}
#endif
