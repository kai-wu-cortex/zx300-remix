/* SPDX-License-Identifier: MIT. Synthetic only. No /dev/fuse, audio or network. */
#define SONY_FEED_ROOT "."
#include "sony_stream_parent.c"
#include <stdlib.h>
#undef NDEBUG
#include <assert.h>
#if defined(__linux__) && defined(ZX_SONY_CATALOG_HANDOFF_TEST)
#include "sony_catalog_controller.h"
static int index_fixture(void){
    struct sc_request q;
    if(recv(3,&q,sizeof(q),MSG_TRUNC)!=sizeof(q)||!sc_request_ok(&q,sc_clock())||
       q.ticket!=42||q.bytes!=262149||q.codec!=ZX_SONY_FLAC||strcmp(q.folder,"ZXStream-R83dF9"))return 31;
    struct sc_report row={42,sc_clock(),6,50};
    if(send(3,&row,sizeof(row),MSG_NOSIGNAL)!=sizeof(row))return 32;
    char ch;
    return recv(3,&ch,1,0)==0?0:33;
}
static bool sc_fixture_read(void *owner,struct sc_observation *out){
    *out=*(struct sc_observation *)owner;
    return true;
}
#endif
#ifdef __linux__
/* Never create a crash dump for a failed fixture on the player. */
#undef assert
#define assert(check) do { if(!(check)){fprintf(stderr,"fixture failed at %d\n",__LINE__);exit(1);} }while(0)
#endif

#define TRACK "./stream-123-456.mp3"
#define READY "ready /tmp/zx-sony-stream-R83dF9/track.flac 262149\n"
static const struct sp_source sample={
    "123",TRACK,"/CloudMusic/stream-123-456.mp3",456,
    {42,900,5,82,6,2,7,65000,44,ZX_SONY_FLAC,262149,8192}
};
static void push(struct sp_parent *p,const char *s){
    size_t n=strlen(s);
    assert(n<=sizeof(p->row)-p->used);
    memcpy(p->row+p->used,s,n);p->used+=n;
}
static void framing(void){
    struct sp_source s=sample;
    assert(sp_source_ok(&s));
    s.song_id="0123";assert(!sp_source_ok(&s));
    s=sample;s.producer_pid++;assert(!sp_source_ok(&s));
    s=sample;s.announcement="/CloudMusic/stream-123-455.mp3";assert(!sp_source_ok(&s));
    s=sample;s.path="./stream-321-456.mp3";assert(!sp_source_ok(&s));
    struct sp_parent p={0};
    struct zx_sony_event e;
    assert(zx_sony_worker_init(&p.worker,&sample.grant,1000));
    push(&p,"ready /tmp/zx-sony-stream-R83");
    assert(sp_frame(&p,1010,NULL,&e)==SP_WAIT);
    push(&p,"dF9/track.flac 262149\nsample 0\n");
    assert(sp_frame(&p,1020,NULL,&e)==ZX_SONY_READY);
    assert(!strcmp(e.path,"/tmp/zx-sony-stream-R83dF9/track.flac"));
    assert(sp_frame(&p,1020,NULL,&e)==ZX_SONY_SAMPLE&&!e.path[0]&&!e.rate);
    struct zx_sony_transport clock={42,5,82,231,6,2,7,65000,44,1,500,ZX_SONY_PLAYER,284,288};
    for(int t=2000;t<=2500;t+=500){
        int n=snprintf(p.row,sizeof(p.row),
            "sample %d 350 1100 %d 288 %d 8192 196608 0 1320000000 %d 794 517 %d 5a5852310500040007",
            t,t-50,(t-1000)*32,(t-1320)*48,(48000<<8)|16);
        assert(n>0&&n+2047<ZX_SONY_LINE_CAP);
        memset(p.row+n,'0',2046);p.used=n+2046;p.row[p.used++]='\n';
        clock.position_ms=t-1500;
        assert(sp_frame(&p,t,&clock,&e)==(t==2000?ZX_SONY_SAMPLE:ZX_SONY_EVIDENCE));
    }
    assert(e.rate==48000&&e.bits==16&&e.position_ms==1000);
    clock.playing=0;
    push(&p,"sample 0\n");
    assert(sp_frame(&p,2550,&clock,&e)==ZX_SONY_SAMPLE&&!e.rate&&!e.bits&&!e.position_ms);
    assert(zx_sony_worker_drain(&p.worker)=='D');
    push(&p,"draining 1 0\ndraining 0 0\ndrained\n");
    assert(sp_frame(&p,2600,NULL,&e)==ZX_SONY_DRAINING&&e.handles==1&&!e.rate);
    assert(sp_frame(&p,2600,NULL,&e)==ZX_SONY_DRAINING&&!e.handles);
    assert(sp_frame(&p,2600,NULL,&e)==ZX_SONY_AWAIT_EXIT);
    assert(zx_sony_worker_finish(&p.worker,0));
    memset(p.row,' ',sizeof(p.row));p.used=sizeof(p.row)-1;
    assert(sp_frame(&p,2800,NULL,&e)==ZX_SONY_INVALID);
    puts("PARENT_FRAMING_OK");
}
static void staged_framing(void){
    struct sp_selection view={{"/tmp/zx-sony-stream-R83dF9/track.flac",9},1,44,true,true};
    assert(sp_exclusive(&view,&sample));
    view.wired=35;assert(!sp_exclusive(&view,&sample));
    view.wired=44;view.matches=2;assert(!sp_exclusive(&view,&sample));
    view.matches=0;assert(!sp_exclusive(&view,&sample));
    view.matches=1;view.released=false;assert(!sp_exclusive(&view,&sample));
    view.released=true;view.storage_local=false;assert(!sp_exclusive(&view,&sample));
    struct sp_parent p={0};
    struct zx_sony_event e;
    struct zx_sony_node node;
    struct zx_sony_approval reserved=sample.grant;
    reserved.entry=reserved.track=reserved.tracks=reserved.duration_ms=0;
    assert(!zx_sony_worker_init(&p.worker,&reserved,1000));
    assert(!zx_sony_worker_stage(&p.worker,&sample.grant,1000));
    assert(zx_sony_worker_stage(&p.worker,&reserved,1000));
    assert(!zx_sony_worker_node(&p.worker,1001,&node));
    push(&p,READY "sample 0\n");
    assert(sp_frame(&p,1010,NULL,&e)==ZX_SONY_CANDIDATE&&!p.ready);
    assert(zx_sony_worker_node(&p.worker,1020,&node)&&node.format==9);
    assert(!strcmp(node.uri,"/tmp/zx-sony-stream-R83dF9/track.flac"));
    assert(sp_frame(&p,1021,NULL,&e)==ZX_SONY_SAMPLE&&!e.rate);
    const struct zx_sony_node observed={"/tmp/zx-sony-stream-R83dF9/track.flac",9};
    assert(zx_sony_worker_bind(&p.worker,1040,&sample.grant,&observed)=='A');
    assert(!p.ready&&!zx_sony_worker_bind(&p.worker,1041,&sample.grant,&observed));
    push(&p,"armed\n");
    assert(sp_frame(&p,1045,NULL,&e)==ZX_SONY_ARMED&&p.armed&&!p.ready&&!e.rate);
    assert(zx_sony_worker_take(&p.worker,1046,&sample.grant,&observed)==1);
    assert(!zx_sony_worker_take(&p.worker,1047,&sample.grant,&observed));
    assert(zx_sony_worker_drain(&p.worker)=='D');
    push(&p,"draining 0 0\ndrained\n");
    assert(sp_frame(&p,1050,NULL,&e)==ZX_SONY_DRAINING);
    assert(sp_frame(&p,1060,NULL,&e)==ZX_SONY_AWAIT_EXIT);
    assert(zx_sony_worker_finish(&p.worker,0));
    puts("PARENT_STAGED_QUEUE_OK");
}
#ifdef __linux__
#include <poll.h>
#include <time.h>
static uint64_t tick(void){
    struct timespec t;assert(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static int child(int argc,char **argv){
    bool catalog=argc==7&&!strcmp(argv[6],"catalog");
    bool staged=catalog||(argc==7&&!strcmp(argv[6],"stage"));
    if(staged)argc--;
    struct sony_feed_job j;
    struct sony_feed f;
    if(!sony_feed_args(argc,argv,&j)||!j.bound)return 7;
#ifdef ZX_SONY_CATALOG_LAB
    if(catalog&&!strcmp(argv[1],"@file")){
        if(!sony_feed_fixed(&f,3,j.total)||f.pinned.st_dev!=j.dev||f.pinned.st_ino!=j.ino||
           !sony_feed_codec(&f,&j)||sp_audio_start(&f,ZX_SONY_FLAC)!=8192)return 7;
        close(3);
    }else
#endif
    if(strcmp(argv[1],TRACK)||!sony_feed_open_job(&f,TRACK,&j))return 7;
    sony_feed_close(&f);
    const char *started=catalog?"ready /contents/MUSIC/ZXStream-R83dF9/track.flac 262149\nsample 0\n":READY "sample 0\n";
    assert(write(1,started,strlen(started))==(ssize_t)strlen(started));
    struct pollfd watch={.fd=0,.events=POLLIN};
    char cmd;
    if(staged){
        if(poll(&watch,1,2000)!=1||read(0,&cmd,1)!=1||cmd!='A')return 10;
        if(write(1,"armed\n",6)!=6)return 11;
    }
    if(poll(&watch,1,2000)!=1||read(0,&cmd,1)!=1||cmd!='D')return 8;
    const char msg[]="draining 1 0\ndraining 0 0\ndrained\n";
    return write(1,msg,sizeof(msg)-1)==(ssize_t)sizeof(msg)-1?0:9;
}
static void fixture(const char *name,const void *buf,size_t n){
    int fd=open(name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
    assert(fd>=0&&write(fd,buf,n)==(ssize_t)n&&!close(fd));
}
static char dir[]="/tmp/zx-parent-test-XXXXXX";
static bool inside;
static void cleanup(void){
    if(!inside)return;
    unlink(TRACK ".state");unlink(TRACK ".ranges");unlink(TRACK);
    if(chdir("/")||rmdir(dir))_exit(20);
    inside=false;
}
static void pipes(void){
    char exe[512];
    ssize_t n=readlink("/proc/self/exe",exe,sizeof(exe));
    assert(n>0&&(size_t)n<sizeof(exe));exe[n]=0;
    assert(!atexit(cleanup)&&mkdtemp(dir));
    if(chdir(dir)){rmdir(dir);exit(21);}
    inside=true;
    printf("FIXTURE %s\n",dir);fflush(stdout);
    static const unsigned char data[65536]={
        'f','L','a','C',0,0,0,34,16,0,16,0,
        [18]=0x0b,0xb8,0x02,0xf0,0x00,0x2f,0x9b,0x80,
        [42]=0x81,0,0x1f,0xd2, /* 8146 bytes of padding */
        [8192]=0xff,0xf8,0x90,0x18
    };
    const char state[]="65536 262149 0\n";
    struct stream_ranges map;
    assert(ranges_init(&map,sample.grant.total));ranges_mark(&map,0,sizeof(data));
    fixture(TRACK,data,sizeof(data));fixture(TRACK ".state",state,sizeof(state)-1);
    fixture(TRACK ".ranges",&map,sizeof(map));
    signal(SIGPIPE,SIG_IGN);
    signal(SIGCHLD,SIG_DFL);
    struct sp_parent p={0};
    struct sp_source s=sample;
    s.grant.issued_ms=tick();
    s.grant.audio_start=42;
    assert(!sp_start(&p,exe,&s,tick())&&!p.active);
    s.grant.audio_start=8192;
    assert(sp_start(&p,exe,&s,tick()));
    assert(!sp_start(&p,exe,&s,tick()));
    int expected[]={ZX_SONY_READY,ZX_SONY_SAMPLE,ZX_SONY_DRAINING,ZX_SONY_DRAINING,ZX_SONY_AWAIT_EXIT,SP_CLEAN};
    const size_t count=sizeof(expected)/sizeof(expected[0]);
    size_t i=0;
    while(p.active&&tick()-s.grant.issued_ms<4000){
        struct zx_sony_event e;
        int r=sp_step(&p,tick(),NULL,&e);
        if(r==SP_WAIT){usleep(5000);continue;}
        assert(i<count&&r==expected[i++]);
        if(r==ZX_SONY_READY)assert(!p.draining&&!e.rate&&p.pin>=0);
        if(r==ZX_SONY_SAMPLE){
            assert(!p.draining&&p.pin>=0&&!e.rate);
            assert(!e.rate&&sp_stop(&p,tick())&&!sp_stop(&p,tick()));
        }
    }
    assert(i==count&&!p.active&&p.events==-1&&p.control==-1&&p.pin==-1);
    s.grant.issued_ms=tick();
    struct sp_source reservation=s;
    reservation.grant.entry=reservation.grant.track=reservation.grant.tracks=reservation.grant.duration_ms=0;
    assert(sp_stage(&p,exe,&reservation,tick()));
    int staged[]={ZX_SONY_CANDIDATE,ZX_SONY_SAMPLE,ZX_SONY_ARMED,ZX_SONY_DRAINING,
                  ZX_SONY_DRAINING,ZX_SONY_AWAIT_EXIT,SP_CLEAN};
    i=0;
    while(p.active&&tick()-s.grant.issued_ms<4000){
        struct zx_sony_event e;
        int r=sp_step(&p,tick(),NULL,&e);
        if(r==SP_WAIT){usleep(5000);continue;}
        assert(i<sizeof(staged)/sizeof(staged[0])&&staged[i++]==r);
        const struct sp_selection row={{"/tmp/zx-sony-stream-R83dF9/track.flac",9},1,44,true,true};
        if(r==ZX_SONY_CANDIDATE){
            assert(!p.ready&&sp_bind(&p,&s,&row,tick()));
            assert(!sp_take(&p,&s,&row,tick()));
        }else if(r==ZX_SONY_ARMED){
            assert(!p.ready&&sp_take(&p,&s,&row,tick())&&p.ready);
            assert(!sp_take(&p,&s,&row,tick())&&sp_stop(&p,tick()));
        }
    }
    assert(i==sizeof(staged)/sizeof(staged[0])&&!p.active&&p.pin==-1);
#ifdef ZX_SONY_CATALOG_LAB
    /* This child only emits text. No MUSIC access, mounts or Sony calls. */
    struct sp_selection empty={.wired=44,.storage_local=true};
    reservation.grant.issued_ms=s.grant.issued_ms=tick();
    assert(!sp_catalog(&p,exe,&reservation,&empty,tick()));
    empty.released=true;empty.wired=35;
    assert(!sp_catalog(&p,exe,&reservation,&empty,tick()));
    empty.wired=44;
    assert(sp_catalog(&p,exe,&reservation,&empty,tick()));
    const struct sp_selection indexed={{"/contents/MUSIC/ZXStream-R83dF9/track.flac",9},1,44,true,true};
    s.grant.track=s.grant.tracks=1;
#ifdef ZX_SONY_CATALOG_HANDOFF_TEST
    struct sc_slot slot={0};
    struct sc_observation obs={s,indexed,50,tick()};
#endif
    i=0;
    while(p.active&&tick()-s.grant.issued_ms<4000){
        struct zx_sony_event e;
        int r=sp_step(&p,tick(),NULL,&e);
        if(r==SP_WAIT){usleep(5000);continue;}
        assert(i<sizeof(staged)/sizeof(staged[0])&&staged[i++]==r);
        if(r==ZX_SONY_CANDIDATE){
            assert(!strcmp(indexed.readback.uri,e.path)&&!p.ready);
#ifdef ZX_SONY_CATALOG_HANDOFF_TEST
            obs.observed_ms=tick();
            assert(sc_transition(&slot,&p,r,&obs,sc_fixture_read,tick()));
#else
            assert(sp_bind(&p,&s,&indexed,tick()));
#endif
        }else if(r==ZX_SONY_ARMED){
#ifdef ZX_SONY_CATALOG_HANDOFF_TEST
            obs.observed_ms=tick();
            assert(sc_transition(&slot,&p,r,&obs,sc_fixture_read,tick()));
            cJSON *j=cJSON_CreateObject();
            assert(j&&sc_status(&slot,tick(),j));
            cJSON *packet=cJSON_GetObjectItemCaseSensitive(j,"sonyCatalog");
            assert(packet&&cJSON_GetObjectItemCaseSensitive(packet,"ticket")->valuedouble==42);
            cJSON_Delete(j);
            const char body[]="{\"entry\":6,\"revision\":50}";
            char *reply=sc_grant(&slot,tick(),"42",body,sizeof(body)-1);
            assert(reply&&p.ready&&strstr(reply,"\"armed\":true"));
            free(reply);
            assert(!sc_grant(&slot,tick(),"42",body,sizeof(body)-1));
            puts("PARENT_CATALOG_HANDOFF_OK");
#else
            assert(sp_take(&p,&s,&indexed,tick()));
#endif
            assert(!sp_take(&p,&s,&indexed,tick())&&sp_stop(&p,tick()));
        }
    }
    assert(i==sizeof(staged)/sizeof(staged[0])&&!p.active&&p.pin==-1);
    puts("PARENT_CATALOG_PIPE_OK");
#ifdef ZX_SONY_CATALOG_HANDOFF_TEST
    struct sc_control ctl={0};
    reservation.grant.issued_ms=tick();
    ctl.current.source=reservation;
    ctl.current.source.grant.duration_ms=65000;
    ctl.current.view=empty;
    assert(sp_catalog(&ctl.pipe,exe,&reservation,&empty,tick()));
    int result=SP_WAIT;
    while(tick()-reservation.grant.issued_ms<4000){
        struct zx_sony_event e;
        result=sc_poll(&ctl,exe,tick(),NULL,&e);
        if(result==SP_FAILED||result==SP_CLEAN)break;
        if(result==ZX_SONY_ARMED){
            assert(ctl.slot.reader==&ctl.pipe&&ctl.last.entry==6&&ctl.last.revision==50);
            const char body[]="{\"entry\":6,\"revision\":50}";
            char *reply=sc_grant(&ctl.slot,tick(),"42",body,sizeof(body)-1);
            assert(reply&&ctl.pipe.ready);free(reply);
            sc_drain(&ctl,tick());
        }
        if(result==SP_WAIT)usleep(5000);
    }
    assert(result==SP_CLEAN&&ctl.slot.consumed&&ctl.terminal&&!ctl.scanning&&!ctl.pipe.active);
    puts("CATALOG_CONTROLLER_OK");
#endif
    /* Exercise the real descriptor handoff, without creating a mount or
     * needing an SD card. Use the synthetic header and zero-filled tail. */
    int writer=open(TRACK,O_WRONLY|O_CLOEXEC);
    assert(writer>=0&&!ftruncate(writer,s.grant.total));
    struct sony_feed probe;
    assert(!sony_feed_fixed(&probe,writer,s.grant.total)&&!close(writer));
    int fd=open(TRACK,O_RDONLY|O_CLOEXEC);
    struct stat file;
    assert(fd>=0&&!fstat(fd,&file)&&!sony_feed_fixed(&probe,fd,s.grant.total-1));
    reservation.path=reservation.announcement=s.path=s.announcement=NULL;
    reservation.producer_pid=s.producer_pid=0;
    reservation.grant.issued_ms=s.grant.issued_ms=tick();
    reservation.grant.file=s.grant.file=file.st_ino;
    assert(!sp_catalog(&p,exe,&reservation,&empty,tick()));
    assert(!sp_catalog_file(&p,exe,&reservation,&empty,tick(),-1));
    assert(sp_catalog_file(&p,exe,&reservation,&empty,tick(),fd));
    assert(!close(fd)&&p.finalized&&p.fixed);
    i=0;
    while(p.active&&tick()-s.grant.issued_ms<4000){
        struct zx_sony_event e;
        int r=sp_step(&p,tick(),NULL,&e);
        if(r==SP_WAIT){usleep(5000);continue;}
        assert(i<sizeof(staged)/sizeof(staged[0])&&staged[i++]==r);
        if(r==ZX_SONY_CANDIDATE)assert(sp_bind(&p,&s,&indexed,tick()));
        if(r==ZX_SONY_ARMED)assert(sp_take(&p,&s,&indexed,tick())&&sp_stop(&p,tick()));
    }
    assert(i==sizeof(staged)/sizeof(staged[0])&&!p.active&&p.pin==-1);
    puts("PARENT_FILE_FD_OK");
#endif
    cleanup();puts("PARENT_REAL_PIPES_OK");
}
#endif
int main(int argc,char **argv){
#ifdef __linux__
#ifdef ZX_SONY_CATALOG_HANDOFF_TEST
    if(argc==1&&!strcmp(argv[0],"sony-catalog-indexer"))return index_fixture();
#endif
    if(argc!=1)return child(argc,argv);
    pipes();
#else
    (void)argc;(void)argv;
#endif
    framing();staged_framing();return 0;
}
