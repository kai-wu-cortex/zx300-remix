/* SPDX-License-Identifier: MIT. Atomic private preferences, one digit per file. */
#ifndef ZX_CLOUD_PREFERENCE_H
#define ZX_CLOUD_PREFERENCE_H
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef CLOUD_DSP_DIR
#define CLOUD_DSP_DIR "/data/rockbox-zx300"
#endif


static inline bool dsp_private_file(const struct stat *st){
    return S_ISREG(st->st_mode)&&st->st_nlink==1&&st->st_uid==geteuid()&&!(st->st_mode&077);
}
static inline unsigned cloud_load_digit(const char *file){
    int dir=open(CLOUD_DSP_DIR,O_RDONLY|O_CLOEXEC|O_DIRECTORY|O_NOFOLLOW);
    if(dir<0)return 0;
    int fd=openat(dir,file,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    close(dir);
    if(fd<0)return 0;
    struct stat st;
    char b[3];
    bool ok=!fstat(fd,&st)&&dsp_private_file(&st)&&st.st_size==2&&
            read(fd,b,sizeof(b))==2&&b[0]>='0'&&b[0]<='7'&&b[1]=='\n';
    close(fd);
    return ok?(unsigned)(b[0]-'0'):0;
}

/* One writer on the launcher control thread. Publish only a closed,
 * flushed file. A failed write leaves the old preference untouched. */
static inline bool cloud_save_bytes(const char *file,const char *data,size_t length){
    if(!length||length>512)return false;
    int dir=open(CLOUD_DSP_DIR,O_RDONLY|O_CLOEXEC|O_DIRECTORY|O_NOFOLLOW);
    if(dir<0)return false;
    struct stat old;
    if(fstatat(dir,file,&old,AT_SYMLINK_NOFOLLOW)?errno!=ENOENT:!dsp_private_file(&old)){
        close(dir);return false;
    }
    static unsigned sequence;
    char tmp[64];
    int fd=-1;
    for(unsigned i=0;i<16;i++){
        snprintf(tmp,sizeof(tmp),".%s.%ld.%u",file,(long)getpid(),++sequence);
        fd=openat(dir,tmp,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        if(fd>=0||errno!=EEXIST)break;
    }
    if(fd<0){close(dir);return false;}
    bool ok=write(fd,data,length)==(ssize_t)length&&!fsync(fd);
    if(close(fd))ok=false;
    if(ok)ok=!renameat(dir,tmp,dir,file);
    if(!ok)unlinkat(dir,tmp,0);
    /* Once renamed, readers see the new value. Do not falsely report a
     * rollback or keep a stale in-memory mask if directory sync fails. */
    else if(fsync(dir))fprintf(stderr,"cloud_preferences=directory_sync_failed\n");
    close(dir);
    return ok;
}
static inline bool cloud_save_digit(const char *file,unsigned mask){
    if(mask>7)return false;
    char data[2]={(char)('0'+mask),'\n'};
    return cloud_save_bytes(file,data,sizeof(data));
}
#endif
