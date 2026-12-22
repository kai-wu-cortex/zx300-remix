/* SPDX-License-Identifier: MIT. No device or codec dependencies. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include "playback_session.h"
#include "stock_route.h"

int main(void){
    assert(!strcmp(stock_route(true,"wired"),"stock-wired"));
    assert(!strcmp(stock_route(true,"balanced"),"stock-balanced"));
    assert(!strcmp(stock_route(false,"sony-bluetooth"),"sony-bluetooth"));
    assert(!strcmp(stock_route(false,"pan-bluetooth"),"pan-bluetooth"));
    assert(!stock_route(false,"wired")&&!stock_route(false,"balanced"));
    assert(!stock_route(true,"pan-bluetooth")&&!stock_route(true,"sony-bluetooth"));
    assert(!stock_route(true,"")&&!stock_route(false,NULL));
    assert(!stock_prefix_ready(1,0)&&!stock_prefix_ready(3,1));
    assert(!stock_prefix_ready(16383,0)&&stock_prefix_ready(16384,0));
    assert(stock_prefix_ready(12000,1));
    assert(stock_event(STOCK_NONE,true,false,false)==STOCK_NONE);
    assert(stock_event(STOCK_PENDING,false,false,false)==STOCK_PENDING);
    assert(stock_event(STOCK_PENDING,true,false,false)==STOCK_MP3);
    assert(stock_event(STOCK_PENDING,false,true,false)==STOCK_FLAC);
    assert(stock_event(STOCK_MP3,false,true,false)==STOCK_MISSING);
    assert(stock_event(STOCK_PENDING,false,false,true)==STOCK_MISSING);

    struct playback_session full={0},stream={0};
    for(unsigned i=0;i<=13;i++){
        assert(!playback_stalled_for_source(&full,i*30000,PB_STARTING,0,i,true));
        assert(playback_stalled(&stream,i*30000,PB_STARTING,0,i)==(i>=6));
    }
    assert(playback_stalled_for_source(&full,390000+PB_START_TIMEOUT,PB_STARTING,0,13,true));
    puts("PASS wired and Bluetooth routing, codec events and progress deadlines");
    return 0;
}
