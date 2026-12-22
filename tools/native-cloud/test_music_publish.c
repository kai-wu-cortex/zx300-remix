/* SPDX-License-Identifier: MIT. Run from a fresh private directory. */
#define _GNU_SOURCE
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <string.h>
#define NETEASE_MUSIC_ROOT "./MUSIC"
#define NCACHE "./cache"
#define OFFLINE NCACHE "/offline"
#include "music_publish.h"
#include "music_tags_read.h"
#include "test_artwork_fixture.h"

static void fixture(const char *path,const char *data,size_t bytes){
    int fd=open(path,O_WRONLY|O_EXCL|O_CREAT,0600);
    assert(fd>=0&&tag_write(fd,data,bytes)&&!close(fd));
}
static void check_text(const char *path,const char *text){
    char got[256]={0};
    int fd=open(path,O_RDONLY);
    assert(fd>=0&&read(fd,got,sizeof(got))==(ssize_t)strlen(text));
    assert(!strcmp(got,text)&&!close(fd));
}
static unsigned be32(const unsigned char *p){
    return ((unsigned)p[0]<<24)|(p[1]<<16)|(p[2]<<8)|p[3];
}
static void inspect(const unsigned char *buf,unsigned size,bool flac,const char *mime,
                    const char *image,unsigned bytes){
    assert(!memcmp(buf+size-5,"AUDIO",5));
    if(flac){
        assert(!memcmp(buf,"fLaC",4)&&buf[42]==4);
        const unsigned char *p=buf+46+(be32(buf+42)&0xffffff);
        assert(p+4<buf+size&&p[0]==0x86);
        unsigned payload=be32(p)&0xffffff;
        assert(payload==32+strlen(mime)+bytes&&p+4+payload==buf+size-5);
        assert(be32(p+4)==3&&be32(p+8)==strlen(mime)&&!memcmp(p+12,mime,strlen(mime)));
        p+=12+strlen(mime);assert(!be32(p)&&be32(p+20)==bytes);
#ifdef ZX300_RUST_LITE
        unsigned side=!strcmp(mime,"image/png")?2:1;
        assert(be32(p+4)==side&&be32(p+8)==side);
#endif
        assert(!memcmp(p+24,image,bytes));
    }else{
        unsigned payload;
        assert(tag_sync(buf+6,&payload)&&payload+10==size-9);
        assert(!memcmp(buf+size-9,"\xff\xfb\x90\x64" "AUDIO",9));
        const unsigned char *p=buf+10;
        while(p+10<buf+size&&memcmp(p,"APIC",4))p+=10+be32(p+4);
        assert(p+10<buf+size&&!memcmp(p,"APIC",4));
        assert(be32(p+4)==bytes+strlen(mime)+4&&!p[10]&&!strcmp((const char *)p+11,mime));
        p+=12+strlen(mime);
        assert(p[0]==3&&!p[1]&&!memcmp(p+2,image,bytes)&&p+2+bytes==buf+size-9);
    }
}
static void exercise(bool flac,const char *cover,const char *mime,unsigned length){
    struct song_tags t;
    cJSON *detail=cJSON_Parse("{\"id\":42,\"name\":\"终曲🌙\",\"ar\":[{\"name\":\"星河\"},"
                              "{\"name\":\"Wind\"}],\"al\":{\"name\":\"重逢\"}}");
    assert(detail);tag_collect(&t,"42",NULL,detail);cJSON_Delete(detail);
    strcpy(t.cover_path,NCACHE "/42.jpg");
    fixture(t.cover_path,cover,length);
    unsigned char mp3[]="\xff\xfb\x90\x64" "AUDIO";
    unsigned char lossless[55]="fLaC\0\0\0\42";
    memcpy(lossless+42,"\206\0\0\4\0\0\0\3AUDIO",13);
    unsigned bytes=flac?sizeof(lossless):sizeof(mp3)-1;
    int in=open("input",O_CREAT|O_RDWR|O_EXCL,0600),out=open("./card/.part",O_CREAT|O_RDWR|O_EXCL,0600);
    assert(in>=0&&out>=0&&tag_write(in,flac?lossless:mp3,bytes));
    zx_tag_cancel_requested=1;assert(!tag_audio(in,out,bytes,&t));zx_tag_cancel_requested=0;
    assert(tag_audio(in,out,bytes,&t)&&library_marked(out,"42"));
    unsigned char buf[8192];off_t n=lseek(out,0,SEEK_END);
    assert(n>0&&n<(off_t)sizeof(buf)&&tag_read(out,0,buf,(size_t)n));
    inspect(buf,(unsigned)n,flac,mime,cover,length);
    /* Invalid replacements must not cause the original picture to be lost. */
    assert(!unlink(t.cover_path));
    if(flac){
        int large=open(t.cover_path,O_CREAT|O_WRONLY|O_EXCL,0600);
        assert(large>=0&&tag_write(large,TEST_COVER_JPEG,sizeof(TEST_COVER_JPEG)-1));
        assert(lseek(large,1048575,SEEK_SET)==1048575);
        assert(tag_write(large,"\xff\xd9",2)&&!close(large));
    }else fixture(t.cover_path,"bad!",4);
    int copy=open("retag",O_CREAT|O_RDWR|O_EXCL,0600);
    assert(copy>=0&&tag_audio(out,copy,(unsigned)n,&t));
    assert(lseek(copy,0,SEEK_END)==n&&tag_read(copy,0,buf,(size_t)n));
    inspect(buf,(unsigned)n,flac,mime,cover,length);
    assert(!close(copy)&&!unlink("retag"));
    char name[LIBRARY_NAME_SIZE];
    assert(library_publish(out,"./card/.part","./card","42","default","Singer","Title",(unsigned)n,name));
    assert(!strcmp(name,flac?"Singer - Title (2).flac":"Singer - Title (2).mp3"));
    assert(!close(in)&&!close(out));
    /* Read back the actual published file through the local library parser.
     * The title and artist must come from the tags, not the filename. */
    const char *path=flac?"./card/Singer - Title (2).flac":"./card/Singer - Title (2).mp3";
    int published=open(path,O_RDONLY);
    struct song_tags local;struct local_picture picture;
    assert(published>=0&&lseek(published,0,SEEK_END)==n);
    tag_read_local(published,(unsigned)n,&local,&picture);
    assert(!strcmp(local.title,"终曲🌙")&&!strcmp(local.artist,"星河、Wind")&&!strcmp(local.album,"重逢"));
    assert(picture.at==(unsigned)n-(flac?5u:9u)-length&&picture.len==length);
    assert(picture.len<=sizeof(buf)&&tag_read(published,picture.at,buf,picture.len));
    assert(!memcmp(buf,cover,length)&&!close(published));
    check_text("./card/Singer - Title.lrc","existing");
    check_text("./card/Singer - Title (2).lrc","[00:01.12]歌\n[00:01.12]〔译〕Song\n");
    assert(!unlink(path));
    assert(!unlink("./card/Singer - Title (2).lrc")&&!unlink(t.cover_path)&&!unlink("input"));
}
int main(void){
    assert(!mkdir(NCACHE,0700)&&!mkdir("./card",0700));
    const char *lrc="[00:01.129]歌\n[00:01.129]〔译〕Song\n";
    fixture(NCACHE "/42.lrc",lrc,strlen(lrc));
    fixture("./card/Singer - Title.lrc","existing",8);
    library_lyric_sidecar("./card/.part","./card/Singer - Title.lrc","42");
    check_text("./card/Singer - Title.lrc","existing");
    for(int i=0;i<2;i++){
        exercise(i,TEST_COVER_JPEG,"image/jpeg",sizeof(TEST_COVER_JPEG)-1);
        exercise(i,TEST_COVER_PNG,"image/png",sizeof(TEST_COVER_PNG)-1);
    }
    return 0;
}
