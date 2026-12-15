/* SPDX-License-Identifier: MIT. The same protocol and timers run on host and ARM. */
#include <assert.h>
#include "playback_session.h"

static int writes, delivered, mode;
static char sent[128];
static int sink(const char *data, size_t n) {
    writes++;
    if(mode==1){errno=EAGAIN;return -1;}
    if(mode==2){errno=EPIPE;return -1;}
    if(mode==3)return (int)n-1;
    if(mode==4){mode=0;errno=EINTR;return -1;}
    assert(n<sizeof(sent));memcpy(sent,data,n);sent[n]=0;
    return (int)n;
}
static void event(const char *line) {
    assert(!strcmp(line, delivered%2 ? "{\"ended\":true}" : "{\"elapsed\":42}"));
    delivered++;
}
int main(void) {
    struct playback_session s={0};
    assert(sizeof(s)<1536);
    assert(!playback_queue(&s,PB_VOLUME,121));
    assert(!playback_queue(&s,PB_SEEK,86400001));
    assert(!playback_queue(&s,PB_PAUSE,2));
    mode=1;
    for(unsigned n=0;n<100000;n++){
        assert(playback_queue(&s,PB_VOLUME,n%121));
        assert(playback_queue(&s,PB_SEEK,n));
        assert(playback_queue(&s,PB_PAUSE,n%2));
        assert(playback_flush(&s,sink,100)==PB_BLOCKED);
    }
    assert(playback_queue(&s,PB_VOLUME,61));
    mode=4;
    assert(playback_flush(&s,sink,101)==PB_SENT);
    assert(!strcmp(sent,"seek 99999\nvolume 61\npause 1\n"));
    int before=writes;assert(playback_flush(&s,sink,102)==PB_SENT&&writes==before);
    mode=1;
    assert(playback_queue(&s,PB_PAUSE,0));
    assert(playback_flush(&s,sink,400)==PB_BLOCKED);
    assert(playback_flush(&s,sink,400+PB_CONTROL_TIMEOUT)==PB_BROKEN);
    for(mode=2;mode<=3;mode++){
        playback_reset(&s);assert(playback_queue(&s,PB_PAUSE,1));
        assert(playback_flush(&s,sink,0)==PB_BROKEN);
    }
    const char *messages="{\"elapsed\":42}\n{\"ended\":true}\n";
    for(size_t split=0;split<=strlen(messages);split++){
        playback_reset(&s);
        playback_feed(&s,messages,split,event);
        playback_feed(&s,messages+split,strlen(messages)-split,event);
        assert(delivered==(int)(split+1)*2);
    }
    delivered=0;
    playback_feed(&s,"old decoder",11,event);playback_reset(&s);
    char large[2048];memset(large,'X',sizeof(large));large[sizeof(large)-1]='\n';
    playback_feed(&s,large,sizeof(large),event);
    playback_feed(&s,"broken\0frame\n",13,event);
    playback_feed(&s,messages,strlen(messages),event);
    assert(delivered==2&&s.invalid==2);
    playback_reset(&s);
    assert(!playback_stalled(&s,1,PB_STARTING,0,0));
    assert(!playback_stalled(&s,50000,PB_STARTING,0,1));
    assert(playback_stalled(&s,50000+PB_START_TIMEOUT,PB_STARTING,0,1));
    assert(!playback_stalled(&s,400000,PB_PAUSED,0,1));
    assert(!playback_stalled(&s,900000,PB_PLAYING,0,1));
    assert(!playback_stalled(&s,900100,PB_PLAYING,10,1));
    /* Background bytes and oscillating buffer flags must not hide a hung sink. */
    assert(playback_stalled(&s,900100+PB_OUTPUT_TIMEOUT,PB_PLAYING,10,2));
    playback_reset(&s);
    assert(!playback_stalled(&s,1,PB_BUFFERING,1,1));
    assert(!playback_stalled(&s,20000,PB_BUFFERING,1,2));
    assert(playback_stalled(&s,20000+PB_BUFFER_TIMEOUT,PB_BUFFERING,1,2));
    /* Sparse FLAC refills can leave the file prefix and elapsed unchanged.
     * Allow a single PCM restart, never an unbounded sequence of flags. */
    playback_reset(&s);
    assert(!playback_stalled(&s,0,PB_BUFFERING,42000,65536));
    assert(!playback_stalled(&s,45000,PB_PLAYING,42000,65536));
    assert(!playback_stalled(&s,46000,PB_BUFFERING,42000,65536));
    assert(playback_stalled(&s,47000,PB_PLAYING,42000,65536));
    playback_reset(&s);
    assert(!playback_stalled(&s,0,PB_BUFFERING,42000,65536));
    assert(playback_stalled(&s,PB_BUFFER_TIMEOUT,PB_PLAYING,42000,65536));
    assert(!playback_stalled(&s,600000,PB_RECOVERING,1,1));
    assert(!playback_stalled(&s,700000,PB_SWITCHING,1,1));
    assert(!playback_stalled(&s,800000,PB_IDLE,1,1));
    /* Repeated infinitesimal progress cannot extend startup forever. */
    playback_reset(&s);
    for(unsigned n=1;n<PB_START_LIMIT;n+=10000)
        assert(!playback_stalled(&s,n,PB_STARTING,0,n));
    assert(playback_stalled(&s,PB_START_LIMIT+1,PB_STARTING,0,1000));
    for(unsigned n=0;n<10000;n++){
        playback_reset(&s);
        assert(playback_queue(&s,PB_SEEK,n));
        playback_feed(&s,"partial",7,event);
        playback_reset(&s);
        assert(!s.used&&!s.pending&&!s.invalid&&!s.tracking);
    }
    puts("PASS: 100k control bursts, split messages, errors, deadlines and 10k session resets");
    return 0;
}
