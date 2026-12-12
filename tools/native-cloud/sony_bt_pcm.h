/* SPDX-License-Identifier: MIT
 * Sony's local PCM ingress, observed on the supported ZX300 development firmware. No radio takeover.
 * The abstract socket address includes all padding bytes (110-byte sockaddr).
 */
#include <sys/socket.h>
#include <sys/un.h>
#include "output_policy.h"
static int bt_fd=-1;
static uint64_t bt_due,bt_startup_until;
static unsigned bt_send_timeout_ms=300;
static void bt_close(void){if(bt_fd>=0)close(bt_fd);bt_fd=-1;bt_due=bt_startup_until=0;bt_send_timeout_ms=300;}
static int bt_send(const void *data,size_t size){
 const unsigned char*p=data;uint64_t until=clock_ms()+bt_send_timeout_ms;if(bt_startup_until>until)until=bt_startup_until;
 while(size&&!stopping){
  ssize_t n=send(bt_fd,p,size,MSG_NOSIGNAL|MSG_DONTWAIT);
  if(n>0){p+=n;size-=n;continue;}
  if(n<0&&errno==EINTR)continue;
  if(n<0&&(errno==EAGAIN||errno==EWOULDBLOCK)&&clock_ms()<until){struct pollfd f={bt_fd,POLLOUT,0};poll(&f,1,10);continue;}
  fprintf(stderr,"Bluetooth PCM send failed: errno=%d (%s), remaining=%zu\n",errno,strerror(errno),size);return -1;
 }return size?-1:0;
}
static void bt_header(unsigned char out[36],unsigned rate){
 const uint32_t values[]={1,28,0,2,0,1,0,16,rate};
 for(unsigned i=0;i<9;i++)for(unsigned j=0;j<4;j++)out[i*4+j]=(unsigned char)(values[i]>>(j*8));
}
static int bt_open(int rate){
 /* These are the two source rates supported by Sony's A2DP path. */
 if(rate!=44100&&rate!=48000){errno=EINVAL;return -1;}
 struct sockaddr_un address;memset(&address,0,sizeof(address));address.sun_family=AF_UNIX;
 strcpy(address.sun_path+1,"pst::services::bttransmitterservice");
 bt_fd=socket(AF_UNIX,SOCK_STREAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);if(bt_fd<0)return -1;
 if(connect(bt_fd,(void*)&address,sizeof(address))<0){bt_close();return -1;}
 bt_startup_until=clock_ms()+2500;
 unsigned char header[36];bt_header(header,(unsigned)rate);
 if(bt_send(header,sizeof(header))<0){bt_close();return -1;}bt_due=clock_ms()*1000;return 0;
}
static int16_t bt_sample(int16_t sample,int level){
 /* Independent attenuation; never changes the Sony/headset volume. */
 return (int16_t)((int64_t)sample*level*level/(120*120));
}
static void bt_pace(unsigned frames,unsigned rate){
 uint64_t t=clock_ms()*1000;
 bt_due=pcm_schedule(bt_due,t,frames,rate);
 while(!stopping&&(t=clock_ms()*1000)<bt_due)
  usleep((useconds_t)((bt_due-t)>5000?5000:bt_due-t));
 bt_due=pcm_schedule(bt_due,t,frames,rate);
}
static int bt_write(const int16_t *input,int frames,int channels,int rate,int level){
 int16_t stereo[MINIMP3_MAX_SAMPLES_PER_FRAME];
 if(frames<=0||frames>MINIMP3_MAX_SAMPLES_PER_FRAME/2||channels<1||channels>2||
    (rate!=44100&&rate!=48000))return -1;
 for(int i=0;i<frames;i++){stereo[2*i]=bt_sample(input[i*channels],level);stereo[2*i+1]=bt_sample(input[i*channels+channels-1],level);}
 /* Bound the lead to one MP3 frame; never dump a whole cached file into IPC. */
 bt_pace((unsigned)frames,(unsigned)rate);
 if(stopping||bt_send(stereo,(size_t)frames*4)<0)return -1;
 bt_due+=(uint64_t)frames*1000000/rate;return frames;
}
