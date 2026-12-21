/* SPDX-License-Identifier: MIT. No network or device required. */
#define _POSIX_C_SOURCE 200809L
#define SONY_FEED_ROOT "."
#include "sony_feed.h"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#ifdef _WIN32
#include <direct.h>
#include <process.h>
#endif

#define TRACK "./stream-123-456.mp3"
#define TOTAL (3u*STREAM_BLOCK+17u)
static struct sony_feed feed;
static uint32_t prefix;
static unsigned char map[1032];
static size_t count;
static bool snapshot(void){
    return sony_feed_snapshot(&feed,&prefix,map,&count);
}
static void bytes(const char *path,size_t size){
    FILE *f=fopen(path,"wb");
    assert(f);
    if(size){assert(!fseek(f,(long)size-1,SEEK_SET));assert(fputc(1,f)==1);}
    assert(!fclose(f));
}
static void state(uint32_t upto,int code){
    char text[48];
    int n=snprintf(text,sizeof(text),"%u %u %d\n",upto,TOTAL,code);
    assert(n>0&&ranges_write(TRACK,".state",text,(size_t)n));
}
static void fixture(void){
    sony_feed_close(&feed);
    remove(TRACK ".ranges");remove(TRACK ".request");remove(TRACK ".request.next");
    bytes(TRACK,TOTAL);state(STREAM_BLOCK,0);
}
static void arguments(void){
    char *argv[]={"reader",TRACK,"196625","flac","45853","4294967301"};
    struct sony_feed_job job;
    assert(sony_feed_args(4,argv,&job)&&!job.bound&&job.flac&&job.total==TOTAL);
    assert(!sony_feed_args(5,argv,&job)&&!sony_feed_args(7,argv,&job));
    assert(sony_feed_args(6,argv,&job)&&job.bound&&job.flac&&job.total==TOTAL);
    assert(job.dev==45853&&job.ino==UINT64_C(4294967301));
    char *invalid[]={"", "0","01"," 17","+18","-19","19 ","2.8","7x","5\n",
                    "18446744073709551616","9999999999999999999999999999"};
    for(int field=2;field<6;field++){
        if(field==3)continue;
        char *saved=argv[field];
        for(size_t i=0;i<sizeof(invalid)/sizeof(invalid[0]);i++){
            argv[field]=invalid[i];assert(!sony_feed_args(6,argv,&job));
        }
        argv[field]=saved;
    }
    argv[5]="18446744073709551615";
    assert(sony_feed_args(6,argv,&job)&&job.ino==UINT64_MAX);
    argv[2]="536870913";assert(!sony_feed_args(6,argv,&job));
    argv[2]="196625";argv[3]="MP3";assert(!sony_feed_args(6,argv,&job));
    argv[3]="mp3";assert(sony_feed_args(6,argv,&job)&&!job.flac);
}
static void header(const unsigned char *data,size_t len){
    FILE *f=fopen(TRACK,"r+b");
    assert(f&&fwrite(data,1,len,f)==len&&!fclose(f));
}
static void binding(void){
    static const unsigned char flac[]={'f','L','a','C',0x80,0,0,34,16,0,16,0};
    static const unsigned char mp3[]={0xff,0xfb,0x90,0x64};
    static const unsigned char tagged[]={'I','D','3',4,0,0,0,0,0,1,0,0xff,0xfb,0x90,0x64};
    struct sony_feed_job job={.total=TOTAL,.flac=true,.bound=true};
    struct stream_ranges r;
    fixture();
    bytes(TRACK,STREAM_BLOCK); /* FLAC grows while its logical total stays fixed. */
    header(flac,sizeof(flac));
    int owner=sony_feed_ro(TRACK);
    assert(owner>=0&&sony_feed_identity(owner,&job.dev,&job.ino));
    assert(ranges_init(&r,TOTAL));ranges_mark(&r,0,STREAM_BLOCK);
    assert(ranges_save(TRACK,&r));
    assert(sony_feed_open_job(&feed,TRACK,&job)&&snapshot());
    sony_feed_close(&feed);
    struct sony_feed_job wrong=job;
    wrong.dev++;assert(!sony_feed_open_job(&feed,TRACK,&wrong)&&feed.fd<0);
    wrong=job;wrong.ino++;assert(!sony_feed_open_job(&feed,TRACK,&wrong)&&feed.fd<0);
    wrong=job;wrong.total--;assert(!sony_feed_open_job(&feed,TRACK,&wrong)&&feed.fd<0);
    wrong=job;wrong.flac=false;assert(!sony_feed_open_job(&feed,TRACK,&wrong)&&feed.fd<0);
    header(mp3,sizeof(mp3)); /* A partial extent is valid only for FLAC. */
    assert(!sony_feed_open_job(&feed,TRACK,&wrong));
    wrong.bound=false;
    assert(sony_feed_open_job(&feed,TRACK,&wrong));sony_feed_close(&feed);
    header(flac,sizeof(flac));
    /* The new generation has the same name, length, codec and sidecars.
     * A new open must not silently take it over, even before first ready. */
    assert(!rename(TRACK,"pinned"));bytes(TRACK,STREAM_BLOCK);header(flac,sizeof(flac));
    assert(!sony_feed_open_job(&feed,TRACK,&job)&&feed.fd<0&&!snapshot());
    assert(!close(owner)&&!remove("pinned"));
    int current=sony_feed_ro(TRACK);
    assert(current>=0&&sony_feed_identity(current,&job.dev,&job.ino)&&!close(current));
    assert(sony_feed_open_job(&feed,TRACK,&job));
    assert(!rename(TRACK,"pinned"));bytes(TRACK,TOTAL);header(flac,sizeof(flac));
    assert(!snapshot()&&!sony_feed_need(&feed,STREAM_BLOCK));
    sony_feed_close(&feed);assert(!remove("pinned"));
    current=sony_feed_ro(TRACK);
    assert(current>=0&&sony_feed_identity(current,&job.dev,&job.ino)&&!close(current));
    header(mp3,sizeof(mp3));assert(!sony_feed_open_job(&feed,TRACK,&job));
    job.flac=false;
    assert(sony_feed_open_job(&feed,TRACK,&job));sony_feed_close(&feed);
    header(tagged,sizeof(tagged));
    assert(sony_feed_open_job(&feed,TRACK,&job));sony_feed_close(&feed);
    /* ID3, AAC sync or a claimed tag end in an unpublished hole is not MP3. */
    header((const unsigned char *)"ID3\x04\0\0\0\0\0\0fLaC",14);
    assert(!sony_feed_open_job(&feed,TRACK,&job));
    header((const unsigned char *)"ID3\x04\0\0\0\x04\0\0",10);
    assert(!sony_feed_open_job(&feed,TRACK,&job));
    header((const unsigned char *)"ID3\x04\0\0\0\0\0\x81",10);
    assert(!sony_feed_open_job(&feed,TRACK,&job));
    header((const unsigned char *)"\xff\xf1\x50\x80",4);
    assert(!sony_feed_open_job(&feed,TRACK,&job));
    header(mp3,sizeof(mp3));state(0,0);
    assert(!sony_feed_open_job(&feed,TRACK,&job));
    state(STREAM_BLOCK,0);ranges_mark(&r,0,TOTAL);assert(ranges_save(TRACK,&r));
    assert(!sony_feed_open_job(&feed,TRACK,&job));
    state(TOTAL,1);assert(!sony_feed_open_job(&feed,TRACK,&job));
}
static void sequential(void){
    fixture();
    assert(!sony_feed_open(&feed,NULL,TOTAL));
    assert(!sony_feed_open(&feed,"./../stream-123-456.mp3",TOTAL));
    assert(!sony_feed_open(&feed,"./stream-123-456.mp3.state",TOTAL));
    assert(!sony_feed_open(&feed,"./stream-123-0.mp3",TOTAL));
    assert(!sony_feed_open(&feed,TRACK,TOTAL+1));
    assert(!sony_feed_open(&feed,TRACK,0));
    assert(!sony_feed_open(&feed,TRACK,CLOUD_AUDIO_MAX+1));
    assert(sony_feed_open(&feed,TRACK,TOTAL));
#ifndef _WIN32
    assert((fcntl(feed.fd,F_GETFL)&O_ACCMODE)==O_RDONLY);
#endif
    assert(snapshot()&&prefix==STREAM_BLOCK&&count==0);
    assert(sony_feed_need(&feed,TOTAL-1)&&ranges_requested(TRACK,TOTAL)==TOTAL);
    assert(!sony_feed_need(&feed,TOTAL));
    state(TOTAL,0);
    assert(snapshot()&&prefix==TOTAL-1&&!feed.verified);
    state(TOTAL,1);
    assert(snapshot()&&prefix==TOTAL&&feed.verified);
    state(TOTAL,0);assert(!snapshot());
    state(TOTAL,1);assert(!snapshot()&&!prefix&&!count);
    sony_feed_close(&feed);sony_feed_close(&feed);assert(!snapshot());
}
static void sparse(void){
    fixture();
    struct stream_ranges r;
    assert(ranges_init(&r,TOTAL));
    ranges_mark(&r,0,STREAM_BLOCK);
    ranges_mark(&r,2*STREAM_BLOCK,3*STREAM_BLOCK);
    assert(ranges_save(TRACK,&r)&&sony_feed_open(&feed,TRACK,TOTAL));
    assert(snapshot()&&count==sizeof(r)&&prefix==STREAM_BLOCK&&!memcmp(map,&r,sizeof(r)));
    assert(sony_feed_need(&feed,2*STREAM_BLOCK+12));
    assert(ranges_requested(TRACK,TOTAL)==TOTAL);
    assert(sony_feed_need(&feed,STREAM_BLOCK+30));
    assert(ranges_requested(TRACK,TOTAL)==STREAM_BLOCK);
    assert(sony_feed_need(&feed,STREAM_BLOCK+31));
    assert(sony_feed_need(&feed,TOTAL-1)&&ranges_requested(TRACK,TOTAL)==3*STREAM_BLOCK);
    /* A tail island is available even when the middle is still sparse. */
    ranges_mark(&r,3*STREAM_BLOCK,TOTAL);assert(ranges_save(TRACK,&r));
    assert(snapshot()&&prefix==STREAM_BLOCK&&map[8]==13);
    /* Producer publishes the bitmap before updating the contiguous prefix.
     * The last block is hidden until the new prefix and checksum arrive. */
    ranges_mark(&r,0,TOTAL);assert(ranges_save(TRACK,&r));assert(snapshot());
    assert(prefix==STREAM_BLOCK&&map[8]==7&&!feed.verified);
    assert(sony_feed_need(&feed,TOTAL-1));
    state(TOTAL,0);assert(snapshot()&&prefix==TOTAL-1&&map[8]==7);
    assert(sony_feed_need(&feed,TOTAL-1));
    state(TOTAL,1);
    assert(snapshot()&&prefix==TOTAL&&map[8]==15);
}
static void revoked(void){
    fixture();
    assert(sony_feed_open(&feed,TRACK,TOTAL));
    state(0,-1);assert(!snapshot());
    state(STREAM_BLOCK,0);assert(!snapshot());
    assert(!sony_feed_need(&feed,STREAM_BLOCK));
    fixture();assert(sony_feed_open(&feed,TRACK,TOTAL));
    state(7,0);assert(!snapshot());
    fixture();assert(sony_feed_open(&feed,TRACK,TOTAL));
    assert(remove(TRACK ".state")==0);assert(!snapshot());
    fixture();assert(sony_feed_open(&feed,TRACK,TOTAL));
    assert(rename(TRACK,"old-file")==0);
    bytes(TRACK,TOTAL);state(TOTAL,1);
    assert(!snapshot());assert(!sony_feed_need(&feed,STREAM_BLOCK));
    sony_feed_close(&feed);assert(!remove("old-file"));
#ifndef _WIN32
    fixture();assert(!rename(TRACK,"old-file"));assert(!symlink("old-file",TRACK));
    assert(!sony_feed_open(&feed,TRACK,TOTAL));
    assert(!remove(TRACK));assert(!remove("old-file"));
#endif
}
static void invalid_data(void){
    fixture();
    bytes(TRACK,STREAM_BLOCK-1);assert(!sony_feed_open(&feed,TRACK,TOTAL));
    bytes(TRACK,TOTAL+1);assert(!sony_feed_open(&feed,TRACK,TOTAL));
    bytes(TRACK,STREAM_BLOCK);assert(sony_feed_open(&feed,TRACK,TOTAL));
    bytes(TRACK,2*STREAM_BLOCK);state(2*STREAM_BLOCK,0);assert(snapshot());
    bytes(TRACK,2*STREAM_BLOCK-1);assert(!snapshot());
    fixture();
    const char *bad[]={"","1 196625 0","1 196625 1\n","1 196625 0\nextra","1 196625 -1\n",
                      "0 196625 2\n","0 196626 0\n","196626 196625 0\n",
                      "1234567890123456789 196625 0\n","1 196625 0 0\n"};
    for(size_t i=0;i<sizeof(bad)/sizeof(bad[0]);i++){
        assert(ranges_write(TRACK,".state",bad[i],strlen(bad[i])));
        assert(!sony_feed_open(&feed,TRACK,TOTAL));
    }
    fixture();
    struct stream_ranges r;
    assert(ranges_init(&r,TOTAL));ranges_mark(&r,0,STREAM_BLOCK);
    assert(ranges_save(TRACK,&r));assert(sony_feed_open(&feed,TRACK,TOTAL));
    assert(!remove(TRACK ".ranges"));assert(!snapshot());sony_feed_close(&feed);
    bytes(TRACK ".ranges",sizeof(r)-1);assert(!sony_feed_open(&feed,TRACK,TOTAL));
    bytes(TRACK ".ranges",sizeof(r)+1);assert(!sony_feed_open(&feed,TRACK,TOTAL));
    r.bits[0]=2;assert(ranges_save(TRACK,&r));assert(!sony_feed_open(&feed,TRACK,TOTAL));
    r.bits[0]=17;assert(ranges_save(TRACK,&r));assert(!sony_feed_open(&feed,TRACK,TOTAL));
    r.bits[0]=5;assert(ranges_save(TRACK,&r));assert(sony_feed_open(&feed,TRACK,TOTAL));
    r.bits[0]=1;assert(ranges_save(TRACK,&r));assert(!snapshot());sony_feed_close(&feed);
    bytes(TRACK,STREAM_BLOCK);r.bits[0]=5;assert(ranges_save(TRACK,&r));
    assert(!sony_feed_open(&feed,TRACK,TOTAL));
    r.bits[0]=1;r.magic=1;assert(ranges_save(TRACK,&r));
    assert(!sony_feed_open(&feed,TRACK,TOTAL));
    r.magic=STREAM_RANGE_MAGIC;r.total=TOTAL-1;assert(ranges_save(TRACK,&r));
    assert(!sony_feed_open(&feed,TRACK,TOTAL));
    r.total=TOTAL;assert(ranges_save(TRACK,&r));assert(sony_feed_open(&feed,TRACK,TOTAL));
    bytes(TRACK ".request.next",8);assert(!sony_feed_need(&feed,STREAM_BLOCK));
    assert(ranges_requested(TRACK,TOTAL)==TOTAL);
}
int main(void){
    char dir[64];
#ifdef _WIN32
    snprintf(dir,sizeof(dir),"feed-test-%d",_getpid());
    assert(!_mkdir(dir)&&!_chdir(dir));
#else
    snprintf(dir,sizeof(dir),"feed-test-%ld",(long)getpid());
    assert(!mkdir(dir,0700)&&!chdir(dir));
#endif
    arguments();binding();sequential();sparse();revoked();invalid_data();fixture();
    assert(!remove(TRACK ".state"));assert(!remove(TRACK));
#ifdef _WIN32
    assert(!_chdir("..")&&!_rmdir(dir));
#else
    assert(!chdir("..")&&!rmdir(dir));
#endif
    puts("SONY_FEED_OK");return 0;
}
