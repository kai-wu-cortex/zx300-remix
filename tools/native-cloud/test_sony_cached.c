/* SPDX-License-Identifier: MIT. Link cJSON and Rust policy. Run in an empty
 * scratch directory. Only the fixture owns files; the probe is read-only. */
#define _GNU_SOURCE
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "cJSON.h"
#ifdef _WIN32
#include <direct.h>
#define mkdir(p,m) _mkdir(p)
/* The CRT's path stat reports a drive number, while fstat reports zero.
 * Only the target test below exercises real inode/symlink semantics. */
static int lstat(const char *path,struct stat *st){
    int rc=stat(path,st);if(!rc)st->st_dev=0;return rc;
}
#define O_CLOEXEC 0
#define O_NONBLOCK O_BINARY
#define O_NOFOLLOW 0
#define LOCK_SH 1
#define LOCK_NB 4
static int busy;
static int flock(int f,int flags){assert(f>=0&&flags==(LOCK_SH|LOCK_NB));return busy?-1:0;}
static ssize_t pread(int fd,void *p,size_t n,off_t off){
    off_t pos=lseek(fd,0,SEEK_CUR);
    if(pos<0||lseek(fd,off,SEEK_SET)!=off)return -1;
    ssize_t got=read(fd,p,n);
    return lseek(fd,pos,SEEK_SET)==pos?got:-1;
}
#else
#include <sys/file.h>
#endif
#define NCACHE "sony-fixture"
#define OFFLINE NCACHE "/offline"
#define NETEASE_MUSIC_ROOT NCACHE "/MUSIC"
#define STATE OFFLINE "/42.mp3.state"
#define LOCK OFFLINE "/.write.lock"
#define META OFFLINE "/42.json"
#define MP3 "Track.mp3"
#define FLAC "Track.flac"
#define RECORD(name) "4096 4096 1\n" name "\nRX2\n"
#define GOOD "{\"id\":\"42\",\"bytes\":4096,\"artist\":\"private\"}"
#include "music_library.h"
static bool cache_id(const char *s){
    size_t n=strlen(s);return n&&n<=18&&strspn(s,"0123456789")==n;
}
static void put(const char *path,const void *p,size_t n){
    FILE *f=fopen(path,"wb");assert(f&&fwrite(p,1,n,f)==n);assert(!fclose(f));
}
#define TEXT(path,s) put(path,s,sizeof(s)-1)
/* Provide only what the local parser would return. The adapter still has
 * to validate the real on-disk state, size, embedded ID and frame headers. */
static bool rotate;
static cJSON *cache_metadata(const char *id){
    if(strcmp(id,"42"))return NULL;
    int audio=library_open(OFFLINE "/42.mp3");
    if(audio<0)return NULL;
    close(audio);
    if(rotate)TEXT(STATE,RECORD("Other.mp3"));
    char data[256];
    FILE *f=fopen(META,"rb");if(!f)return NULL;
    size_t n=fread(data,1,sizeof(data)-1,f);fclose(f);data[n]=0;
    return cJSON_Parse(data);
}
#include "sony_cached.h"
#ifdef __linux__
#include "rust-lite/policy.h"
#endif
#include "sony_match.h"

static void check(const char *file,const char *codec,int rate){
    char *s=sony_cached_track("42");assert(s);
    cJSON *j=cJSON_ParseWithOpts(s,NULL,1);
    assert(cJSON_IsObject(j)&&cJSON_GetArraySize(j)==3);
    assert(!strcmp(cJSON_GetStringValue(cJSON_GetObjectItem(j,"name")),file));
    assert(!strcmp(cJSON_GetStringValue(cJSON_GetObjectItem(j,"codec")),codec));
    assert(cJSON_GetObjectItem(j,"rate")->valueint==rate);
    cJSON_Delete(j);free(s);
}
int main(void){
    assert(!mkdir(NCACHE,0700)&&!mkdir(OFFLINE,0700)&&library_dirs(true));
    assert(!sony_cached_track(NULL)&&!sony_cached_track("")&&!sony_cached_track("../42"));
    unsigned char mp3[4096]={0},flac[4096]={0};
    memcpy(mp3,"ID3\3\0\0\0\0\0\30PRIV\0\0\0\16\0\0zx300-remix\0" "42",34);
    memcpy(mp3+34,"\xff\xfb\x90\0",4);memcpy(mp3+34+417,"\xff\xfb\x90\0",4);
    put(LIBRARY_DIR "/" MP3,mp3,sizeof(mp3));put(LIBRARY_DIR "/Other.mp3",mp3,sizeof(mp3));
    TEXT(META,GOOD);TEXT(STATE,RECORD(MP3));
    assert(!sony_cached_track("42"));TEXT(LOCK,"");
    check(MP3,"MP3",44100);
    sony_reader.lookup=1;
    assert(!sony_arm(180002,"42","42",0)&&!sony_reader.armed);
    check(MP3,"MP3",44100);
    sony_reader.lookup=250;
    assert(!sony_arm(350,"42","43",0)&&!sony_reader.armed);
    check(MP3,"MP3",44100);
    sony_reader.lookup=255;sony_reader.ticket=32;
    assert(!sony_arm(400,"42","42",33)&&!sony_reader.armed);
    assert(!sony_target_current("42"));
    check(MP3,"MP3",44100);
    sony_reader.lookup=260;sony_reader.ticket=33;
    assert(sony_arm(500,"42","42",33)&&sony_reader.armed==500);
    const char player[]="/system/vendor/sony/bin/hagodaemon\0MediaStoreService\0PlayerService\0";
    assert(zx_sony_reader_kind(1,player,sizeof(player)-1)==1);
    struct sony_read_point p={.time=850,.trigger=17,.incarnation=85,.tid=794,.pid=284,.fd=25};
    const char one[]="pos: 1024\nflags: 0\n",two[]="pos: 2048\nflags: 0\n";
    assert(!zx_sony_read_progress(&sony_reader.previous,&p,one,sizeof(one)-1,4096,0));
    p.time+=1000;
    assert(zx_sony_read_progress(&sony_reader.previous,&p,two,sizeof(two)-1,4096,1));
    p.time+=1000;
    assert(!zx_sony_read_progress(&sony_reader.previous,&p,two,sizeof(two)-1,4096,1));
#ifdef __linux__
    struct zx_sony_history inactive={0};
    assert(!sony_correlate(p.time,&inactive,false)&&!sony_reader.previous.time);
#endif
    assert(!sony_arm(4000,"42","42",33)&&!sony_reader.armed);
    check(MP3,"MP3",44100);
    assert(sony_target_current("42")&&!sony_target_current("43"));
    assert(!strcmp(sony_target.path,LIBRARY_DIR "/" MP3));
    TEXT(STATE,"");
    assert(!sony_target_current("42"));
    TEXT(STATE,RECORD(MP3));
    assert(!sony_cached_track("43"));
    assert(!sony_target_current("42"));
    rotate=true;assert(!sony_cached_track("42"));rotate=false;
    TEXT(STATE,RECORD(MP3));
#ifdef _WIN32
    check(MP3,"MP3",44100);sony_reader.lookup=10;
    busy=1;assert(!sony_arm(50,"42","42",0));assert(!sony_cached_track("42"));busy=0;
#else
    check(MP3,"MP3",44100);sony_reader.lookup=10;
    int w=open(LOCK,O_RDWR);assert(w>=0&&!flock(w,LOCK_EX|LOCK_NB));
    assert(!sony_arm(50,"42","42",0));
    assert(!sony_cached_track("42"));close(w);
    assert(!symlink(MP3,LIBRARY_DIR "/Link.mp3"));
    TEXT(STATE,RECORD("Link.mp3"));assert(!sony_cached_track("42"));
    assert(!unlink(LIBRARY_DIR "/Link.mp3"));
    TEXT(STATE,RECORD(MP3));
#endif
    TEXT(META,"{\"id\":\"72\",\"bytes\":4096}");assert(!sony_cached_track("42"));
    TEXT(META,"{\"id\":\"42\",\"bytes\":4097}");assert(!sony_cached_track("42"));
    TEXT(META,GOOD);
    TEXT(STATE,"4096 4096 1\nTrack.mp3\n");assert(!sony_cached_track("42"));
    TEXT(STATE,"4095 4096 0\nTrack.mp3\nRX2\n");assert(!sony_cached_track("42"));
    TEXT(STATE,RECORD("../Track.mp3"));assert(!sony_cached_track("42"));
    TEXT(STATE,RECORD(MP3));mp3[33]='3';put(LIBRARY_DIR "/" MP3,mp3,sizeof(mp3));
    assert(!sony_cached_track("42"));mp3[33]='2';mp3[34+417]=0;
    put(LIBRARY_DIR "/" MP3,mp3,sizeof(mp3));assert(!sony_cached_track("42"));
    mp3[34+417]=0xff;put(LIBRARY_DIR "/" MP3,mp3,sizeof(mp3)-1);
    assert(!sony_cached_track("42"));
    memcpy(flac,"fLaC\0\0\0\42\20\0\20\0",12);
    uint64_t info=((uint64_t)96000<<44)|((uint64_t)1<<41)|((uint64_t)23<<36)|960000;
    for(unsigned i=0;i<8;i++)flac[25-i]=(unsigned char)(info>>(i*8));
    memcpy(flac+42,"\204\0\0\44\13\0\0\0ZX300 Remix",19);
    flac[61]=1;flac[65]=13;memcpy(flac+69,"NETEASE_ID=42",13);
    put(LIBRARY_DIR "/" FLAC,flac,sizeof(flac));TEXT(STATE,RECORD(FLAC));
    check(FLAC,"FLAC",96000);
    assert(sony_target_current("42"));
    put(LIBRARY_DIR "/" FLAC,mp3,sizeof(mp3));assert(!sony_cached_track("42"));
    assert(!sony_target_current("42"));
    puts("Sony RX2 MP3, FLAC, identity, short reads, writer lock, rotated state, handoff and read progression passed.");
    return 0;
}
