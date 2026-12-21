/* SPDX-License-Identifier: MIT. Exercise the real Rust worker + C frame
 * parser, with synthetic Sony page ticks, file reads and owner records. */
#define SONY_FEED_ROOT "."
#include "sony_stream_parent.c"
#ifndef __linux__
/* The Windows test feeds frames directly and never links a pipe launcher. */
extern bool sp_take(struct sp_parent *,const struct sp_source *,const struct sp_selection *,uint64_t);
#endif
#include "sony_online_clock.h"
#undef NDEBUG
#include <assert.h>
static unsigned kind;
static unsigned role(uint32_t tid,uint32_t *pid,uint64_t *incarnation){
    assert(tid==288);*pid=284;*incarnation=231;return kind;
}
static void test_jack(unsigned jack){
    struct sp_parent p={.active=true,.ready=true};
    struct sc_slot s={.reader=&p,.ticket=42,.revision=50,.entry=6,.duration=65000,
                      .output=jack,.generation=5,.file=82,.consumed=true};
    const unsigned other=jack==35?44:35;
    struct sc_play_clock c={0};
    cJSON *j=cJSON_CreateObject();
    sc_clock_status(&c,&s,900,j,0);
    sc_clock_status(&c,&s,910,j,other);
    assert(!c.sent&&!c.wired_jack&&!cJSON_GetObjectItem(j,"sonyTransport"));
    sc_clock_status(&c,&s,1000,j,jack);
    uint32_t value;
    assert(sc_u32(cJSON_GetObjectItem(j,"sonyTransport"),"wiredJack",&value)&&value==jack);
    cJSON_Delete(j);
    unsigned routes[]={3,4,other,jack};
    char msg[192];
    for(unsigned i=0;i<4;i++){
        int n=snprintf(msg,sizeof(msg),"{\"ticket\":42,\"challenge\":1,\"entry\":6,\"position\":100,"
            "\"duration\":65000,\"track\":1,\"tracks\":1,\"route\":%u}",routes[i]);
        struct sc_play_clock test=c;
        assert(sc_clock_reply(&test,&s,1020,msg,n)==(routes[i]==jack));
        assert(!test.witnessed&&!sc_clock_verified(&test,1020));
        if(routes[i]==jack)c=test;
    }
    assert(c.matched&&c.route==jack);
    j=cJSON_CreateObject();sc_clock_status(&c,&s,1100,j,jack);cJSON_Delete(j);
    const char changed[]="{\"ticket\":42,\"challenge\":2,\"entry\":6,\"position\":200,"
        "\"duration\":65000,\"track\":1,\"tracks\":1,\"route\":1}";
    struct sc_play_clock different=c;
    assert(!sc_clock_reply(&different,&s,1110,changed,sizeof(changed)-1)&&!different.matched);
    j=cJSON_CreateObject();sc_clock_status(&c,&s,1105,j,other);cJSON_Delete(j);
    assert(!c.sent&&!c.matched&&!c.wired_jack);
    assert(!sc_clock_reply(&c,&s,1110,changed,sizeof(changed)-1));
}
static void test_transfer(struct sc_play_clock c,const struct sc_slot *s){
    /* Begin with a clock witnessed by the real Rust worker. */
    assert(c.witnessed&&c.challenge==3);
    int at=2500;
    for(int i=1;i<=128;i++){
        at+=500;
        cJSON *j=cJSON_CreateObject();sc_clock_status(&c,s,at-15,j,s->output);cJSON_Delete(j);
        char body[192];
        int n=snprintf(body,sizeof(body),"{\"ticket\":42,\"challenge\":%u,\"entry\":6,\"position\":%d,"
            "\"duration\":65000,\"track\":1,\"tracks\":1,\"route\":2}",c.challenge,1000+500*i);
        assert(sc_clock_reply(&c,s,at,body,n));
        assert(sc_clock_at_end(&c,s,at)==(i==128));
    }
    assert(!c.moving&&!sc_clock_verified(&c,at));
    char msg[192];
    for(unsigned op=4;op<=6;op++){
        int n=snprintf(msg,sizeof(msg),"{\"ticket\":42,\"challenge\":%u,\"entry\":6,\"revision\":50,"
            "\"route\":2,\"operation\":%u}",c.challenge,op);
        struct sc_play_clock one=c,busy=c;
        assert(!sc_clock_control(&one,s,at,msg,n,true));
        assert(!sc_clock_request(&busy,s,at,msg,n,false,true));
        assert(!sc_clock_request(&busy,s,at,msg,n,true,true));
        assert(!sc_clock_request(&one,s,at+751,msg,n,true,true));
        assert(sc_clock_request(&one,s,at+50,msg,n,true,true)==op);
        assert(!sc_clock_request(&one,s,at+55,msg,n,true,true));
        if(op==6){
            one=c;one.end_at=0;assert(!sc_clock_request(&one,s,at,msg,n,true,true));
            one=c;one.end_at=at-2001;assert(!sc_clock_request(&one,s,at,msg,n,true,true));
        }
    }
}
/* The 2.02 position trace contains whole-second values. At 500 ms
 * polling there is no new media timestamp on every other response. */
static void second_clock(struct sp_parent *p,struct sc_slot *s,unsigned reader){
    struct sc_play_clock c={0};
    for(unsigned t=1500;t<=6000;t+=500){
        unsigned pos=60000+(t/1000-1)*1000;
        cJSON *j=cJSON_CreateObject();sc_clock_status(&c,s,t-25,j,s->output);cJSON_Delete(j);
        char body[192];
        int n=snprintf(body,sizeof(body),"{\"ticket\":42,\"challenge\":%u,\"entry\":6,\"position\":%u,"
            "\"duration\":65000,\"track\":1,\"tracks\":1,\"route\":44}",c.challenge,pos);
        assert(sc_clock_reply(&c,s,t-10,body,n));
        struct zx_sony_transport obs;
        struct zx_sony_event e;
        bool observed=sc_clock_observe(&c,s,t,&obs);
        n=snprintf(p->row,sizeof(p->row),
            "sample %u 350 1100 %u 288 %u 4096 196608 0 1320000000 %u 794 517 %u 5a5852310500040007",
            t,t-50,8192+(t-1000)*32,(t-1320)*48,(48000<<8)|16);
        assert(n>0&&n+2047<ZX_SONY_LINE_CAP);
        memset(p->row+n,'0',2046);p->used=n+2046;p->row[p->used++]='\n';
        int result=sp_frame(p,t,observed?&obs:NULL,&e);
        sc_clock_event(&c,s,t,result,&e);
        bool tick=t>=3000&&t<6000&&t%1000==0;
        assert(sc_clock_verified(&c,t)==(tick&&reader==ZX_SONY_PLAYER));
        assert(!!c.shared_at==(tick&&reader==ZX_SONY_SHARED_TASK));
        assert(sc_clock_at_end(&c,s,t)==(t==6000&&reader==ZX_SONY_PLAYER));
    }
}
static void run(unsigned reader,bool file,bool conflict,bool seconds){
    struct sp_parent p={.active=true,.attribute=role,.fixed=file,.finalized=file};
    struct sc_slot s={.reader=&p,.ticket=42,.revision=50,.entry=6,.duration=65000,
                      .output=44,.generation=5,.file=82,.consumed=true};
    struct sc_play_clock c={0};
    assert(!sc_clock_start_expired(&c,0,20000));
    assert(!sc_clock_start_expired(&c,1000,999));
    assert(!sc_clock_start_expired(&c,1000,15999));
    assert(sc_clock_start_expired(&c,1000,16000));
    struct zx_sony_event e;
    struct zx_sony_approval g={42,900,5,82,0,0,0,0,44,ZX_SONY_FLAC,262149,8192};
    struct zx_sony_node node={"/contents/MUSIC/ZXStream-R83dF9/track.flac",9};
    kind=reader;
    assert(zx_sony_worker_catalog(&p.worker,&g,1000));
    p.used=snprintf(p.row,sizeof(p.row),"ready %s 262149\n",node.uri);
    assert(sp_frame(&p,1010,NULL,&e)==ZX_SONY_CANDIDATE);
    g.track=g.tracks=1;g.entry=6;g.duration_ms=65000;
    assert(zx_sony_worker_bind(&p.worker,1040,&g,&node)=='A');
    memcpy(p.row,"armed\n",6);p.used=6;
    assert(sp_frame(&p,1045,NULL,&e)==ZX_SONY_ARMED);
    assert(zx_sony_worker_take(&p.worker,1046,&g,&node));
    p.ready=true;
    if(seconds){
        second_clock(&p,&s,reader);
        assert(zx_sony_worker_drain(&p.worker)=='D');
        assert(!zx_sony_worker_finish(&p.worker,-1));
        return;
    }
    for(int t=1500;t<=2500;t+=500){
        cJSON *status=cJSON_CreateObject();
        sc_clock_status(&c,&s,t-20,status,s.output);
        assert(cJSON_GetObjectItem(status,"sonyTransport"));cJSON_Delete(status);
        char body[224];
        int size=snprintf(body,sizeof(body),"{\"ticket\":42,\"challenge\":%u,\"entry\":6,\"position\":%d,"
            "\"duration\":65000,\"track\":1,\"tracks\":1,\"route\":2}",c.challenge,t-1500);
        assert(!sc_clock_reply(&c,&s,t-10,body,size-1));
        assert(sc_clock_reply(&c,&s,t-10,body,size));
        assert(!sc_clock_reply(&c,&s,t-10,body,size));
        struct zx_sony_transport obs;
        bool valid=sc_clock_observe(&c,&s,t,&obs);
        if(t==1500){assert(!valid&&sc_clock_start_expired(&c,1046,16046));continue;}
        assert(!sc_clock_start_expired(&c,1046,16046));
        assert(valid&&obs.reader==ZX_SONY_UNKNOWN&&obs.tid==0);
        int n=snprintf(p.row,sizeof(p.row),
            "sample %d 350 1100 %d 288 %d 8192 196608 0 1320000000 %d 794 517 %d 5a5852310500040007",
            t,t-50,(t-1000)*32,(t-1320)*48,(48000<<8)|16);
        assert(n>0&&n+2047<ZX_SONY_LINE_CAP);
        memset(p.row+n,'0',2046);p.used=n+2046;p.row[p.used++]='\n';
        if(file)p.used=snprintf(p.row,sizeof(p.row),
            "sample %d 350 1100 %d 288 %d 8192 262149 2 1320000000 %d 794 517 %d -\n",
            t,t-50,(t-1000)*32,(t-1320)*48,(48000<<8)|16);
        if(conflict)p.finalized=!file;
        int result=sp_frame(&p,t,&obs,&e);
        if(conflict){
            assert(result==ZX_SONY_SAMPLE&&!e.handle&&!e.rate&&!e.bits);
            sc_clock_event(&c,&s,t,result,&e);
            assert(!c.witnessed&&!sc_clock_verified(&c,t));
            continue;
        }
        if(reader==ZX_SONY_PLAYER&&t==2500)
            assert(result==(file?ZX_SONY_FILE_EVIDENCE:ZX_SONY_EVIDENCE));
        if(reader==ZX_SONY_SHARED_TASK&&t==2500)
            assert(result==(file?ZX_SONY_SHARED_FILE_PCM:ZX_SONY_SHARED_PCM));
        sc_clock_event(&c,&s,t,result,&e);
        assert(!!c.shared_at==(reader==ZX_SONY_SHARED_TASK&&t==2500));
        assert(c.witnessed==(reader==ZX_SONY_PLAYER&&t==2500));
        assert(sc_clock_verified(&c,t)==(reader==ZX_SONY_PLAYER&&t==2500));
    }
    if(conflict){
        assert(zx_sony_worker_drain(&p.worker)=='D');
        assert(!zx_sony_worker_finish(&p.worker,-1));
        return;
    }
    assert(!sc_clock_verified(&c,3300));
    if(reader==ZX_SONY_PLAYER)test_transfer(c,&s);
    unsigned elapsed=0;
    assert(sc_clock_prefetch(&c,&s,2500,&elapsed)==(reader==ZX_SONY_PLAYER));
    assert(elapsed==(reader==ZX_SONY_PLAYER?1000:0));
    assert(!sc_clock_prefetch(&c,&s,3300,&elapsed));
    s.revoked=true;assert(!sc_clock_prefetch(&c,&s,2500,&elapsed));s.revoked=false;
    const char pause[]="{\"ticket\":42,\"challenge\":3,\"entry\":6,\"revision\":50,\"route\":2,\"operation\":1}";
    assert(!sc_clock_control(&c,&s,3300,pause,sizeof(pause)-1,false));
    assert(!sc_clock_control(&c,&s,2500,pause,sizeof(pause)-2,false));
    assert(sc_clock_control(&c,&s,2500,pause,sizeof(pause)-1,false)==(reader==ZX_SONY_PLAYER));
    assert(!sc_clock_control(&c,&s,2500,pause,sizeof(pause)-1,false));
    cJSON *j=cJSON_CreateObject();sc_clock_status(&c,&s,2510,j,s.output);
    const cJSON *pkt=cJSON_GetObjectItem(j,"sonyTransport");
    assert(!!cJSON_IsTrue(cJSON_GetObjectItem(pkt,"completeFile"))==file);
    assert(!!cJSON_IsTrue(cJSON_GetObjectItem(pkt,"confirmed"))==(reader==ZX_SONY_PLAYER));
    assert(!!cJSON_IsTrue(cJSON_GetObjectItem(pkt,"sharedPcm"))==(reader==ZX_SONY_SHARED_TASK));
    if(reader==ZX_SONY_SHARED_TASK){
        assert(cJSON_GetObjectItem(pkt,"rate")->valueint==48000&&!c.witnessed);
        struct sc_play_clock copy=c;
        cJSON *late=cJSON_CreateObject();
        sc_clock_status(&copy,&s,3201,late,s.output);
        assert(!cJSON_GetObjectItem(cJSON_GetObjectItem(late,"sonyTransport"),"sharedPcm"));
        cJSON_Delete(late);
    }
    cJSON_Delete(j);
    const char stopped[]="{\"ticket\":42,\"challenge\":4,\"entry\":6,\"position\":1000,"
        "\"duration\":65000,\"track\":1,\"tracks\":1,\"route\":2}";
    const char resume[]="{\"ticket\":42,\"challenge\":4,\"entry\":6,\"revision\":50,\"route\":2,\"operation\":2}";
    assert(!sc_clock_control(&c,&s,2511,resume,sizeof(resume)-1,true));
    assert(sc_clock_reply(&c,&s,2512,stopped,sizeof(stopped)-1)&&!c.moving&&!c.proven&&!c.shared_at);
    assert(!sc_clock_prefetch(&c,&s,2512,&elapsed));
    struct sc_play_clock busy=c;
    assert(!sc_clock_control(&busy,&s,2513,resume,sizeof(resume)-1,false));
    assert(!sc_clock_control(&busy,&s,2513,resume,sizeof(resume)-1,true));
    assert(sc_clock_control(&c,&s,2513,resume,sizeof(resume)-1,true)==(reader==ZX_SONY_PLAYER));
    j=cJSON_CreateObject();sc_clock_status(&c,&s,2514,j,s.output);cJSON_Delete(j);
    const char wrong[]="{\"ticket\":42,\"challenge\":5,\"entry\":7,\"position\":1090,"
        "\"duration\":65000,\"track\":1,\"tracks\":1,\"route\":2}";
    assert(!sc_clock_reply(&c,&s,2520,wrong,sizeof(wrong)-1)&&!c.matched&&!c.proven);
    assert(!sc_clock_start_expired(&c,1046,16046));
    assert(zx_sony_worker_drain(&p.worker)=='D');
    p.used=snprintf(p.row,sizeof(p.row),"draining 0 0\ndrained\n");
    assert(sp_frame(&p,2600,NULL,&e)==ZX_SONY_DRAINING);
    assert(sp_frame(&p,2610,NULL,&e)==ZX_SONY_AWAIT_EXIT);
    assert(zx_sony_worker_finish(&p.worker,0));
}
int main(void){
    test_jack(35);test_jack(44);
    puts("JACK_OK live 35/44, mismatches, unplug, stale reply, USB/BT, no false evidence");
    for(unsigned kind=0;kind<=ZX_SONY_SHARED_TASK;kind++){
        run(kind,false,false,false);run(kind,true,false,false);
        run(kind,false,false,true);
    }
    puts("WHOLE_SECONDS_OK duplicates never prove playback, natural end requires verified player");
    run(ZX_SONY_SHARED_TASK,false,true,false);run(ZX_SONY_SHARED_TASK,true,true,false);
    puts("SHARED_OUTPUT_OK live/file PCM visible, no decoder proof, no controls, expiry and pause");
    run(ZX_SONY_PLAYER,true,true,false);run(ZX_SONY_PLAYER,false,true,false);
    puts("CLOCK_OK catalog, single use, expiry, shared/scanner/unknown rejected, live and pinned reads, PCM, wrong entry, end and step");
    return 0;
}
