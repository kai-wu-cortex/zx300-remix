/* SPDX-License-Identifier: MIT. Standalone tag and audio payload regression. */
#define _GNU_SOURCE
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#ifdef _WIN32
#include <io.h>
#include <direct.h>
#define O_CLOEXEC 0
#define O_NOFOLLOW 0
#define O_NONBLOCK 0
#define lstat stat
#define mkdir(p,m) _mkdir(p)
static ssize_t pread(int fd,void *data,size_t n,off_t at){
    if(lseek(fd,at,SEEK_SET)<0)return -1;
    return read(fd,data,(unsigned)n);
}
#else
#define O_BINARY 0
#endif
#define OFFLINE "./offline"
#define NETEASE_MUSIC_ROOT "./MUSIC"
#include "music_library.h"
#include "music_tags.h"
static void exercise(const unsigned char *input,unsigned bytes,const struct song_tags *t,bool valid){
    FILE *src=tmpfile(),*dst=tmpfile();assert(src&&dst);
    int in=fileno(src),out=fileno(dst);
    assert(tag_write(in,input,bytes));
    assert(tag_audio(in,out,bytes,t)==valid);
    if(valid){
        assert(library_marked(out,t->id)&&!library_marked(out,"77"));
        off_t n=lseek(out,0,SEEK_END);unsigned char buf[8192];assert(n>0&&n<(off_t)sizeof(buf));
        assert(tag_read(out,0,buf,n));assert(!memcmp(buf+n-5,"AUDIO",5));
        if(!memcmp(input,"fLaC",4)){
            assert(!memcmp(input+8,buf+8,34));
            unsigned size=buf[43]*65536u+buf[44]*256u+buf[45];
            assert(buf[42]==4&&buf[46+size]==(128|6)&&!memcmp(buf+50+size,"COVER",5));
            unsigned at=65,found=0;
            for(unsigned i=0;i<tag_u32le(buf+61);i++){
                unsigned len=tag_u32le(buf+at);at+=4;
                assert(at+len<=46+size);
                if(len==strlen("TITLE=中文😀")&&!memcmp(buf+at,"TITLE=中文😀",len))found++;
                if(len==9&&!memcmp(buf+at,"GENRE=Pop",9))found++;
                at+=len;
            }
            assert(found==2&&at==46+size);
        }else{
            unsigned size;assert(buf[3]==3&&tag_sync(buf+6,&size)&&size+10==(unsigned)n-5);
            assert(!memcmp(buf+34,"TIT2",4));
            assert(!memcmp(buf+44,"\1\xff\xfe\x2d\x4e\x87\x65\x3d\xd8\x00\xde",11));
        }
    }
    fclose(dst);fclose(src);
}
int main(int argc,char **argv){
    assert(library_open("../unsafe")<0);
    cJSON *detail=cJSON_Parse("{\"id\":42,\"name\":\"  中文😀 \",\"ar\":[{\"name\":\"甲\"},{\"name\":\"乙\"}],\"al\":{\"name\":\"专辑\"},\"no\":3,\"cd\":\"1\"}");
    cJSON *row=cJSON_Parse("{\"name\":\"Fallback\",\"artist\":\"Singer\"}");
    struct song_tags t;tag_collect(&t,"41",row,detail);assert(!strcmp(t.title,"Fallback"));
    tag_collect(&t,"42",row,detail);assert(!strcmp(t.artist,"甲、乙")&&!strcmp(t.album,"专辑"));
    assert(!strcmp(t.track,"3")&&!strcmp(t.disc,"1"));
    char buf[12];assert(!tag_clean(buf,sizeof(buf),"\xc0\x80"));
    assert(!tag_clean(buf,sizeof(buf),"\xed\xa0\x80"));
    assert(tag_clean(buf,sizeof(buf),"  小\t  星  ")&&!strcmp(buf,"小 星"));
    unsigned char mp3[]="ID3\4\0\0\0\0\0\3oldAUDIO";
    exercise(mp3,sizeof(mp3)-1,&t,true);
    mp3[9]=127;exercise(mp3,sizeof(mp3)-1,&t,false);
    unsigned char flac[128]="fLaC\0\0\0\42";
    unsigned pos=54;
    tag_le(flac+50,2);
    pos+=tag_comment(flac+pos,"TITLE","old");pos+=tag_comment(flac+pos,"GENRE","Pop");
    tag_be(flac+42,pos-46);flac[42]=4;
    memcpy(flac+pos,"\206\0\0\5COVERAUDIO",14);
    exercise(flac,pos+14,&t,true);
    flac[46]=255;exercise(flac,pos+14,&t,false);
    if(argc==3){
        int in=open(argv[1],O_RDONLY|O_BINARY),out=open(argv[2],O_RDWR|O_CREAT|O_EXCL|O_BINARY,0600);
        assert(in>=0&&out>=0);
        off_t n=lseek(in,0,SEEK_END);assert(n>0&&tag_audio(in,out,(unsigned)n,&t)&&library_marked(out,"42"));
        close(in);close(out);
    }
    cJSON_Delete(detail);cJSON_Delete(row);
    puts("Unicode, MP3, FLAC, cover, comments, audio bytes, malformed tags and ID binding passed.");
    return 0;
}
