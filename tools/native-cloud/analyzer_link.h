/* SPDX-License-Identifier: MIT
 * Private anonymous duplex datagrams. A late UI loses samples, never audio.
 * The child has no analyzer work until the UI renews a short lease.
 */
#ifndef ZX_ANALYZER_LINK_H
#define ZX_ANALYZER_LINK_H
#include <sys/socket.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include "analyzer_packet.h"
#ifdef ZX_ANALYZER_PLAYER
static int az_out=-1;
static unsigned az_epoch=1,az_drops;
static void az_connect(void){
    const char *s=getenv("ZX_ANALYZER_FD");if(!s)return;
    char *end;long fd=strtol(s,&end,10);int type=0;socklen_t len=sizeof(type);
    if(*end||fd<3||fd>65535||getsockopt((int)fd,SOL_SOCKET,SO_TYPE,&type,&len)||type!=SOCK_DGRAM)return;
    az_out=(int)fd;fcntl(az_out,F_SETFD,FD_CLOEXEC);
}
static void az_submit(const void *pcm,unsigned n,unsigned rate,unsigned channels,unsigned bits,int flac,unsigned kbps){
    static uint64_t until,next;
    static struct az_packet pkt;
    if(az_out<0||!n||n>AZ_BLOCK||channels<1||channels>(flac?8u:2u))return;
    uint64_t ms=clock_ms();
    if(ms>=next){
        next=ms+48;
        uint64_t expiry;
        while(recv(az_out,&expiry,sizeof(expiry),MSG_DONTWAIT)==sizeof(expiry))until=expiry;
    }
    if(ms>=until)return;
    pkt.sent_ms=ms;
    pkt.seq++;pkt.epoch=az_epoch;pkt.rate=rate;pkt.channels=channels;pkt.bits=bits;
    pkt.frames=n;pkt.flac=flac;pkt.kbps=kbps;pkt.drops=az_drops;
    if(flac)memcpy(pkt.data,pcm,n*2*sizeof(int32_t));
    else{
        const int16_t *input=pcm;
        for(unsigned i=0;i<n;i++){
            pkt.data[2*i]=input[i*channels]*65536;
            pkt.data[2*i+1]=input[i*channels+channels-1]*65536;
        }
    }
    (void)send(az_out,&pkt,offsetof(struct az_packet,data)+n*2*sizeof(int32_t),MSG_NOSIGNAL|MSG_DONTWAIT);
}
#else
static int az_fd=-1;
static unsigned az_generation;
static void az_detach(void){
    if(az_fd>=0)close(az_fd);
    az_fd=-1;az_generation++;
}
static void az_pair(int pair[2]){
    if(socketpair(AF_UNIX,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0,pair)<0){
        pair[0]=pair[1]=-1;return;
    }
    int size=512*1024;
    setsockopt(pair[1],SOL_SOCKET,SO_SNDBUF,&size,sizeof(size));
}
static void az_pass(int fd){
    if(fd<3)return;
    char number[24];snprintf(number,sizeof(number),"%d",fd);
    if(fcntl(fd,F_SETFD,0)==0)setenv("ZX_ANALYZER_FD",number,1);
}
#endif
#endif
