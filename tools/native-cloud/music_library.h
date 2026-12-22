/* SPDX-License-Identifier: MIT
 * The decoder still takes a private offline/<id>.mp3 key. A second line
 * in its private .state identifies completed audio in the Walkman library.
 * A single progress line is the original private cache format. */
#ifndef ZX_MUSIC_LIBRARY_H
#define ZX_MUSIC_LIBRARY_H
#include "quality.h"
#include <stdint.h>
#include <strings.h>
#include <errno.h>
#include <sys/statvfs.h>
#define LIBRARY_DIR NETEASE_MUSIC_ROOT "/NetEase"
#ifndef NETEASE_CARD
#define NETEASE_CARD "/contents_ext"
#endif
#define CARD_LIBRARY NETEASE_CARD "/MUSIC/NetEase"
#define LIBRARY_NAME_SIZE 240

/* The empty mount point exists even without a card. Pin the actual volume
 * before creating anything and walk each directory without following links. */
static int library_card(bool writing){
    int fd=open(NETEASE_CARD,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return -1;
    struct stat st,parent;
    struct statvfs space;
    if(fstat(fd,&st)||fstatat(fd,"..",&parent,0)||st.st_dev==parent.st_dev||
       (writing&&(fstatvfs(fd,&space)||(space.f_flag&ST_RDONLY)))){
        close(fd);return -1;
    }
    return fd;
}
/* Keys never contain an absolute path. Bound depth and byte length on
 * both the writer and decoder, including records read from removable media. */
#define LIBRARY_FOLDER_SIZE 192
#define LIBRARY_CARD_ROOT NETEASE_CARD "/MUSIC"
static bool library_component(const char *p){
    if(!p||!*p||*p=='.'||strpbrk(p,"/\\:*?\"<>|"))return false;
    for(;*p;p++)if((unsigned char)*p<32||*p==127)return false;
    return true;
}
static bool library_folder_sd(const char *key){return !strncmp(key,"sd:",3);}
static const char *library_relative(const char *key){
    if(!key||strlen(key)>=LIBRARY_FOLDER_SIZE)return NULL;
    if(!strncmp(key,"i:",2))return key+2;
    if(library_folder_sd(key))return key+3;
    return NULL;
}
static bool library_folder_valid(const char *key){
    const char *rel=library_relative(key);
    if(!rel||!*rel)return rel!=NULL;
    char buf[LIBRARY_FOLDER_SIZE],*rest=buf,*p;
    strcpy(buf,rel);
    unsigned depth=0;
    while((p=strsep(&rest,"/")))if(++depth>12||!library_component(p))return false;
    return true;
}
static bool library_folder_path(const char *key,char *dest,size_t cap){
    if(!library_folder_valid(key))return false;
    const char *rel=library_relative(key);
    int n=snprintf(dest,cap,"%s%s%s",library_folder_sd(key)?LIBRARY_CARD_ROOT:NETEASE_MUSIC_ROOT,*rel?"/":"",rel);
    return n>0&&(size_t)n<cap;
}
static int library_child(int parent,const char *name,bool create){
    if(create&&mkdirat(parent,name,0700)&&errno!=EEXIST)return -1;
    int fd=openat(parent,name,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    struct stat a,b;
    if(fd>=0&&(fstat(parent,&a)||fstat(fd,&b)||a.st_dev!=b.st_dev)){close(fd);return -1;}
    return fd;
}
static int library_folder_open(const char *key,bool create){
    if(!library_folder_valid(key))return -1;
    int fd;
    if(library_folder_sd(key)){
        int parent=library_card(create);
        if(parent<0)return -1;
        fd=library_child(parent,"MUSIC",create);close(parent);
    }else{
        if(create&&mkdir(NETEASE_MUSIC_ROOT,0700)&&errno!=EEXIST)return -1;
        fd=open(NETEASE_MUSIC_ROOT,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
    }
    char buf[LIBRARY_FOLDER_SIZE],*rest=buf,*p;
    strcpy(buf,library_relative(key));
    while(fd>=0&&rest&&*rest&&(p=strsep(&rest,"/"))){
        int child=library_child(fd,p,create);
        close(fd);fd=child;
    }
    return fd;
}
static bool library_audio_name(const char *name){
    const char *dot=strrchr(name,'.');
    return dot&&dot!=name&&(!strcasecmp(dot,".mp3")||!strcasecmp(dot,".flac"));
}
/* Local songs are read-only. Pin every component and the actual file.
 * The UI, a mutable card and an old queue are not trusted path sources. */
static inline bool library_local_scope(const char *path){
    return path&&(!strncmp(path,NETEASE_MUSIC_ROOT "/",sizeof(NETEASE_MUSIC_ROOT))||
                  !strncmp(path,LIBRARY_CARD_ROOT "/",sizeof(LIBRARY_CARD_ROOT)));
}
static int library_local_open(const char *path,const char *sidecar){
    if(!path||strlen(path)>450)return -1;
    const char *rel,*prefix;
    if(!strncmp(path,NETEASE_MUSIC_ROOT "/",sizeof(NETEASE_MUSIC_ROOT))){
        rel=path+sizeof(NETEASE_MUSIC_ROOT);prefix="i:";
    }else if(!strncmp(path,LIBRARY_CARD_ROOT "/",sizeof(LIBRARY_CARD_ROOT))){
        rel=path+sizeof(LIBRARY_CARD_ROOT);prefix="sd:";
    }else return -1;
    const char *slash=strrchr(rel,'/'),*name=slash?slash+1:rel;
    if(!library_component(name)||!library_audio_name(name)||(slash&&slash==rel))return -1;
    char key[LIBRARY_FOLDER_SIZE],other[272];
    int n=snprintf(key,sizeof(key),"%s%.*s",prefix,slash?(int)(slash-rel):0,rel);
    if(n<0||(size_t)n>=sizeof(key)||(slash&&slash[-1]=='/'))return -1;
    if(sidecar){
        n=snprintf(other,sizeof(other),"%.*s.%s",(int)(strrchr(name,'.')-name),name,sidecar);
        if(n<0||(size_t)n>=sizeof(other)||!library_component(other))return -1;
        name=other;
    }
    int dir=library_folder_open(key,false);
    if(dir<0)return -1;
    int fd=openat(dir,name,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
    struct stat a,b;
    if(fd>=0&&(fstat(dir,&a)||fstat(fd,&b)||a.st_dev!=b.st_dev||!S_ISREG(b.st_mode)||
              b.st_size<=0||(uint64_t)b.st_size>CLOUD_AUDIO_MAX)){close(fd);fd=-1;}
    close(dir);return fd;
}
static inline bool library_local_path_valid(const char *path){
    int fd=library_local_open(path,NULL);
    if(fd<0)return false;
    close(fd);return true;
}

static bool library_directory(const char *path,bool create){
    struct stat st;
    if(create&&mkdir(path,0700)&&errno!=EEXIST)return false;
    return !lstat(path,&st)&&S_ISDIR(st.st_mode);
}
static inline bool library_dirs(bool create){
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
    char id[19],path[540],data[576];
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
        char legacy_folder[LIBRARY_FOLDER_SIZE];
        const char *folder="i:NetEase";
        if(version){
            *version++=0;tagged=true;
            if(!strcmp(version,"RX2-SD"))folder="sd:NetEase";
            else if(!strncmp(version,"RX3\n",4)){
                folder=version+4;
                /* Older fork builds used "." and unprefixed internal names.
                 * Only normalize here, then apply the same component checks. */
                if(!*folder)return -1;
                if(!strcmp(folder,"."))folder="i:";
                else if(!strchr(folder,':')){
                    if(strlen(folder)>sizeof(legacy_folder)-3)return -1;
                    strcpy(legacy_folder,"i:");strcat(legacy_folder,folder);
                    folder=legacy_folder;
                }
            }
            else if(strcmp(version,"RX2"))return -1;
        }
        char directory[320];
        if(!(tagged?library_safe_name(name):library_name_valid(name,id))||
           !library_folder_path(folder,directory,sizeof(directory)))return -1;
        int len_path=snprintf(path,sizeof(path),"%s/%s",directory,name);
        if(len_path<0||(size_t)len_path>=sizeof(path))return -1;
        int dir=library_folder_open(folder,false);
        if(dir<0)return -1;
        f=openat(dir,name,flags);close(dir);
    }else{
        snprintf(path,sizeof(path),"%s",key);
        f=open(path,flags);
    }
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
