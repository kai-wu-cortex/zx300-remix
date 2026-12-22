/* SPDX-License-Identifier: MIT. Paged, read-only MUSIC browser adapted from
 * lsq2060373200-tech/zx300-remix 9afb59a. No Sony database writes. */
#ifndef ZX_LOCAL_MUSIC_H
#define ZX_LOCAL_MUSIC_H
#include "music_tags_read.h"
#include "cloud_preference.h"
#include <sys/socket.h>
#include <sys/wait.h>
#include <dirent.h>
#define LOCAL_PAGE_SIZE 20
#define LOCAL_FOLDER_FILE "native-cloud-folder"
static char local_folder[LIBRARY_FOLDER_SIZE]="i:";
static void library_folder_load(const char *file,char *key){
    int dir=open(CLOUD_DSP_DIR,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_DIRECTORY);
    if(dir<0)return;
    int fd=openat(dir,file,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    close(dir);
    if(fd<0)return;
    char data[LIBRARY_FOLDER_SIZE];
    struct stat st;
    if(!fstat(fd,&st)&&dsp_private_file(&st)&&st.st_size>1&&
       st.st_size<(off_t)sizeof(data)&&read(fd,data,sizeof(data))==st.st_size){
        data[st.st_size]=0;
        if(!memchr(data,0,(size_t)st.st_size)&&library_folder_valid(data))strcpy(key,data);
    }
    close(fd);
}
static bool library_folder_save(const char *file,const char *key,char *value,bool writing){
    int fd=library_folder_open(key,false);
    if(fd<0)return false;
    struct statvfs space;
    bool ok=!writing||(!fstatvfs(fd,&space)&&!(space.f_flag&ST_RDONLY));
    close(fd);
    if(!ok||!cloud_save_bytes(file,key,strlen(key)))return false;
    strcpy(value,key);return true;
}
struct local_audio_info {
    const char *format;
    unsigned duration_ms;
    unsigned bitrate;
    unsigned sample_rate;
    unsigned bits;
    unsigned channels;
};
static bool local_audio_info_read(int fd,off_t size,struct local_audio_info *out){
    memset(out,0,sizeof(*out));
    if(fd<0)return false;
    unsigned char head[10],data[42];
    ssize_t head_len=pread(fd,head,sizeof(head),0);
    if(head_len<4)return false;
    if(!memcmp(head,"fLaC",4)){
        if(pread(fd,data,sizeof(data),0)!=(ssize_t)sizeof(data)||(data[4]&0x7f)||
           data[5]||data[6]||data[7]!=34)return false;
        out->format="flac";
        unsigned rate=((unsigned)data[18]<<12)|((unsigned)data[19]<<4)|(data[20]>>4);
        unsigned channels=((data[20]>>1)&7)+1;
        unsigned bits=(((data[20]&1)<<4)|(data[21]>>4))+1;
        unsigned long long samples=((unsigned long long)(data[21]&0x0f)<<32)|
            ((unsigned long long)data[22]<<24)|((unsigned long long)data[23]<<16)|
            ((unsigned long long)data[24]<<8)|data[25];
        out->sample_rate=rate;out->bits=bits;out->channels=channels;
        if(rate&&samples&&(samples*1000ULL)/rate<=INT32_MAX)
            out->duration_ms=(unsigned)((samples*1000ULL)/rate);
        if(out->duration_ms)out->bitrate=(unsigned)(((unsigned long long)size*8*1000)/out->duration_ms);
        return true;
    }
    off_t at=0;
    if(!memcmp(head,"ID3",3)){
        unsigned n;
        if(head_len!=10||!tag_sync(head+6,&n))return false;
        at=10+n;
    }
    if(at>=size)return false;
    unsigned char b[4096];
    ssize_t n=pread(fd,b,sizeof(b),at);

    if(n<4)return false;
    static const unsigned br1[16]={0,32,40,48,56,64,80,96,112,128,160,192,224,256,320,0};
    static const unsigned br2[16]={0,8,16,24,32,40,48,56,64,80,96,112,128,144,160,0};
    static const unsigned sr1[3]={44100,48000,32000},sr2[3]={22050,24000,16000},sr25[3]={11025,12000,8000};
    for(ssize_t i=0;i+4<=n;i++){
        if(b[i]!=0xff||(b[i+1]&0xe0)!=0xe0)continue;
        unsigned version=(b[i+1]>>3)&3,layer=(b[i+1]>>1)&3,index=(b[i+2]>>4)&15,sri=(b[i+2]>>2)&3;
        if(version==1||layer!=1||!index||index==15||sri>=3)continue;
        unsigned kbps=version==3?br1[index]:br2[index];
        if(!kbps)continue;
        unsigned rate=version==3?sr1[sri]:version==2?sr2[sri]:sr25[sri];
        out->format="mp3";out->bitrate=kbps*1000;out->sample_rate=rate;
        out->channels=((b[i+3]>>6)==3)?1:2;
        out->duration_ms=(unsigned)(((unsigned long long)(size-at)*8)/kbps);
        return true;
    }
    return false;
}
static cJSON *local_source_info(const char *path){
    struct stat st;
    struct local_audio_info info;
    int fd=library_local_open(path,NULL);
    if(fd<0)return NULL;
    bool ok=!fstat(fd,&st)&&local_audio_info_read(fd,st.st_size,&info);
    close(fd);
    if(!ok||!info.format)return NULL;
    const char *level;
    if(!strcmp(info.format,"flac"))
        level=(info.sample_rate>48000||info.bits>16)?"hires":"lossless";
    else
        level=info.bitrate>=256000?"exhigh":"standard";
    cJSON *q=cJSON_CreateObject();
    if(!q)return NULL;
    cJSON_AddStringToObject(q,"level",level);
    cJSON_AddStringToObject(q,"requested",level);
    cJSON_AddStringToObject(q,"format",info.format);
    cJSON_AddNumberToObject(q,"br",info.bitrate);
    cJSON_AddNumberToObject(q,"sr",info.sample_rate);
    cJSON_AddNumberToObject(q,"bitDepth",info.bits);
    return q;
}
static unsigned long long local_id_hash(const char *text){
    unsigned long long h=1469598103934665603ULL;
    for(const unsigned char *p=(const unsigned char*)text;*p;p++){h^=*p;h*=1099511628211ULL;}
    return h;
}
/* A remounted card or changed file must invalidate a stale queue entry. */
static void local_id(char id[19],const char *path,const struct stat *st){
    unsigned long long h=local_id_hash(path);
    h^=(unsigned long long)st->st_size*1099511628211ULL;
    h^=(unsigned long long)st->st_ino*16777619ULL;
    h^=(unsigned long long)st->st_mtime*2654435761ULL;
    snprintf(id,19,"9%017llu",h%100000000000000000ULL);
}
static bool local_track_valid(const char *id,const char *path){
    int fd=library_local_open(path,NULL);if(fd<0)return false;
    struct stat st;
    bool ok=!fstat(fd,&st);
    close(fd);
    if(!ok)return false;
    char expected[19];local_id(expected,path,&st);
    return !strcmp(expected,id);
}
static bool local_cover_install(const char *id,const char *audio){
    if(!local_track_valid(id,audio))return false;
    char dest[520],tmp[560];
    snprintf(dest,sizeof(dest),NCACHE "/%s.jpg",id);
    snprintf(tmp,sizeof(tmp),"%s.part.%ld",dest,(long)getpid());
    static const char *const extensions[]={"jpg","jpeg","png",NULL};
    for(unsigned i=0;i<4;i++){
        int fd=library_local_open(audio,extensions[i]);
        if(fd<0)continue;
        struct local_picture pic={0,0};
        struct stat st;
        if(!fstat(fd,&st)){
            if(i==3){
                struct song_tags t;
                tag_read_local(fd,(unsigned)st.st_size,&t,&pic);
            }else if(artwork_info(fd,NULL,NULL))pic.len=(unsigned)st.st_size;
        }
        if(!pic.len){close(fd);continue;}
        int out=open(tmp,O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if(out<0){close(fd);return false;}
        bool ok=tag_copy(fd,out,pic.at,pic.len)&&artwork_info(out,NULL,NULL);
        close(fd);
        if(close(out))ok=false;
        if(ok&&rename(tmp,dest)==0)return true;
        unlink(tmp);
    }
    return false;
}
static bool local_lyrics_read(const char *audio,char *out,size_t size){
    if(!size)return false;
    *out=0;
    int fd=library_local_open(audio,"lrc");
    if(fd<0)return false;
    ssize_t got=read(fd,out,size-1);close(fd);
    if(got<=0)return false;
    out[got]=0;
    return true;
}
static void local_subfolders(cJSON *list,int dir,const char *prefix,unsigned *remaining,unsigned *visits){
    DIR *d=fdopendir(dir);
    if(!d){close(dir);return;}
    struct dirent *e;
    while(*remaining&&*visits&&(e=readdir(d))){
        --*visits;
        if((e->d_type!=DT_DIR&&e->d_type!=DT_UNKNOWN)||!library_component(e->d_name))continue;
        char next[LIBRARY_FOLDER_SIZE];
        int n=snprintf(next,sizeof(next),"%s%s%s",prefix,*library_relative(prefix)?"/":"",e->d_name);
        if(n<=0||(size_t)n>=sizeof(next)||!library_folder_valid(next))continue;
        int fd=library_child(dir,e->d_name,false);
        if(fd<0)continue;
        if(!cJSON_AddItemToArray(list,cJSON_CreateString(next))){close(fd);break;}
        --*remaining;
        local_subfolders(list,fd,next,remaining,visits);
    }
    closedir(d);
}
static bool local_list_folders(cJSON *j,const char *current){
    cJSON *items=cJSON_AddArrayToObject(j,"folders");
    if(!items)return false;
    const char *roots[]={"i:","sd:"};
    bool truncated=false;
    for(unsigned i=0;i<2;i++){
        int fd=library_folder_open(roots[i],false);
        if(fd<0)continue;
        cJSON_AddItemToArray(items,cJSON_CreateString(roots[i]));
        unsigned count=110,visits=20000;
        local_subfolders(items,fd,roots[i],&count,&visits);
        if(!count||!visits)truncated=true;
    }
    cJSON_AddBoolToObject(j,"truncated",truncated);
    cJSON_AddStringToObject(j,"current",current);
    return true;
}
static bool local_list_tracks(cJSON *j,unsigned offset){
    char root[320];
    if(!library_folder_path(local_folder,root,sizeof(root)))return false;
    int dir=library_folder_open(local_folder,false);
    if(dir<0)return false;
    DIR *d=fdopendir(dir);
    if(!d){close(dir);return false;}
    cJSON *items=cJSON_AddArrayToObject(j,"items");
    if(!items){closedir(d);return false;}
    unsigned found=0,shown=0;
    bool more=false;
    struct dirent *e;
    while((e=readdir(d))){
        if(!library_audio_name(e->d_name)||!library_component(e->d_name))continue;
        char path[451];
        int n=snprintf(path,sizeof(path),"%s/%s",root,e->d_name);
        if(n<=0||(size_t)n>=sizeof(path))continue;
        struct stat st;
        if(fstatat(dir,e->d_name,&st,AT_SYMLINK_NOFOLLOW)||!S_ISREG(st.st_mode)||
           st.st_size<=0||(uint64_t)st.st_size>CLOUD_AUDIO_MAX)continue;
        if(found++<offset)continue;
        if(shown==LOCAL_PAGE_SIZE){more=true;break;}
        int fd=library_local_open(path,NULL);
        if(fd<0||fstat(fd,&st)){if(fd>=0)close(fd);--found;continue;}
        struct song_tags t;
        struct local_audio_info info;
        tag_read_local(fd,(unsigned)st.st_size,&t,NULL);
        local_audio_info_read(fd,st.st_size,&info);
        close(fd);
        char id[19],name[256],art[512];
        local_id(id,path,&st);
        snprintf(name,sizeof(name),"%s",e->d_name);
        char *ext=strrchr(name,'.');if(ext)*ext=0;
        cJSON *o=cJSON_CreateObject();
        if(!o||!cJSON_AddItemToArray(items,o)){cJSON_Delete(o);closedir(d);return false;}
        snprintf(art,sizeof(art),NCACHE "/%s.jpg",id);
        cJSON_AddStringToObject(o,"id",id);
        /* Keep even heavily escaped labels below the 60 KiB IPC cap. */
        char title[192],artist[160],album[160];
        tag_clean(title,sizeof(title),*t.title?t.title:name);
        tag_clean(artist,sizeof(artist),t.artist);
        tag_clean(album,sizeof(album),t.album);
        cJSON_AddStringToObject(o,"name",title);
        cJSON_AddStringToObject(o,"artist",artist);
        cJSON_AddStringToObject(o,"album",album);
        cJSON_AddStringToObject(o,"source",library_folder_sd(local_folder)?"SD卡":"本机");
        cJSON_AddStringToObject(o,"localPath",path);
        cJSON_AddBoolToObject(o,"local",true);
        cJSON_AddBoolToObject(o,"artLocal",!access(art,R_OK));
        cJSON_AddNumberToObject(o,"duration",info.duration_ms);
        shown++;
    }
    closedir(d);
    cJSON_AddStringToObject(j,"folder",local_folder);
    cJSON_AddNumberToObject(j,"offset",offset);
    cJSON_AddNumberToObject(j,"total",found);
    cJSON_AddBoolToObject(j,"more",more);
    return true;
}

/* A single bounded response, no persistent index and no UI-thread recursion.
 * Reaping is independent of whether the client still polls this page. */
enum local_kind { LOCAL_TRACKS=1, LOCAL_FOLDERS, LOCAL_DESTINATIONS };
#define LOCAL_REPLY_MAX 60000
static struct {
    int fd,kind;
    unsigned offset;
    uint64_t start;
    pid_t pid;
    bool failed;
} local_job;
static void local_scan_tick(bool active){
    if(!local_job.kind)return;
    bool expired=!active||now()-local_job.start>25000;
    if(local_job.pid>0){
        int status=0;
        if(expired)kill(local_job.pid,SIGKILL);
        pid_t result=native_poll_child(local_job.pid,&status);
        if(result==0)return;
        local_job.failed=result<0||!WIFEXITED(status)||WEXITSTATUS(status)!=0;
        local_job.pid=0;
    }
    if(expired){close(local_job.fd);local_job.kind=0;}
}
static int local_request(int kind,unsigned offset,char **out){
    local_scan_tick(true);
    if(local_job.kind&&(local_job.kind!=kind||local_job.offset!=offset)){
        local_scan_tick(false);
        if(local_job.kind)return 202;
    }
    if(local_job.kind){
        if(local_job.pid)return 202;
        char *data=local_job.failed?NULL:malloc(LOCAL_REPLY_MAX+1);
        ssize_t n=data?recv(local_job.fd,data,LOCAL_REPLY_MAX,MSG_DONTWAIT):-1;
        close(local_job.fd);local_job.kind=0;
        if(n<=0){free(data);return 503;}
        data[n]=0;*out=data;return 200;
    }
    int pair[2];
    if(socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0,pair))return 503;
    pid_t pid=fork();
    if(pid<0){close(pair[0]);close(pair[1]);return 503;}
    if(!pid){
        close(pair[0]);
        signal(SIGTERM,SIG_DFL);signal(SIGALRM,SIG_DFL);alarm(22);
        for(int i=3;i<256;i++)if(i!=pair[1])close(i);
        cJSON *j=cJSON_CreateObject();
        bool ok=j&&(kind==LOCAL_TRACKS?local_list_tracks(j,offset):
                  local_list_folders(j,kind==LOCAL_FOLDERS?local_folder:library_download_current()));
        char *payload=ok?cJSON_PrintUnformatted(j):NULL;
        size_t n=payload?strlen(payload):0;
        ok=n&&n<=LOCAL_REPLY_MAX&&send(pair[1],payload,n,MSG_NOSIGNAL|MSG_DONTWAIT)==(ssize_t)n;
        _exit(ok?0:1);
    }
    close(pair[1]);local_job.fd=pair[0];local_job.kind=kind;
    local_job.offset=offset;local_job.pid=pid;local_job.start=now();
    return 202;
}
#endif
