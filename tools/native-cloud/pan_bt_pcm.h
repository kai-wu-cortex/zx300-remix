/* SPDX-License-Identifier: MIT
 * Optional unified PAN/A2DP transport. Reuses the bounded Sony transport send
 * and pacing helpers, but never opens the Sony ingress or touches its mixer.
 */
#include "pcm_resample.h"
#ifndef PAN_PCM_SOCKET
#define PAN_PCM_SOCKET "/tmp/zx300-pan-r22/audio.sock"
#endif
static struct pcm_resampler pan_resampler;
static int pan_bt_open(void){
 struct sockaddr_un address;memset(&address,0,sizeof(address));address.sun_family=AF_UNIX;
 strcpy(address.sun_path,PAN_PCM_SOCKET);
 bt_fd=socket(AF_UNIX,SOCK_STREAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);if(bt_fd<0)return -1;
 if(connect(bt_fd,(void*)&address,sizeof(address))<0){bt_close();return -1;}
 // PAN and A2DP share ACL credits. A screen transition can withhold credits
 // for several seconds; retain PCM and retry rather than abort at 300 ms.
 // Keep this bounded and cancellable; Sony's separate ingress stays at 300 ms.
 bt_send_timeout_ms=5000;
 bt_startup_until=clock_ms()+2500;
 const unsigned char header[12]={'Z','P','C','M',0x80,0xbb,0,0,2,0,0,0};
 if(bt_send(header,sizeof(header))<0){bt_close();return -1;}
 unsigned char ack[8];size_t used=0;uint64_t deadline=clock_ms()+1000;
 while(used<sizeof(ack)&&!stopping&&clock_ms()<deadline){
  ssize_t n=recv(bt_fd,ack+used,sizeof(ack)-used,MSG_DONTWAIT);
  if(n>0)used+=(size_t)n;
  else if(n<0&&(errno==EAGAIN||errno==EINTR)){struct pollfd f={bt_fd,POLLIN,0};poll(&f,1,10);}
  else break;
 }
 const unsigned char expected[8]={'Z','A','C','K',0x80,0xbb,0,0};
 if(used!=sizeof(ack)||memcmp(ack,expected,sizeof(ack))){bt_close();return -1;}
 memset(&pan_resampler,0,sizeof(pan_resampler));bt_due=clock_ms()*1000;return 0;
}
static int pan_bt_write(const int16_t *input,int frames,int channels,int rate,int level){
 if(rate<8000||rate>48000||channels<1||channels>2||frames<0||frames>MINIMP3_MAX_SAMPLES_PER_FRAME/2)return -1;
 uint64_t t=clock_ms()*1000;if(t>bt_due+100000)bt_due=t;
 while(!stopping&&(t=clock_ms()*1000)<bt_due)usleep((useconds_t)((bt_due-t)>5000?5000:bt_due-t));
 int16_t block[512];unsigned used=0;
 for(int i=0;i<frames;i++){
  int16_t output[12];unsigned n=pcm_resample(&pan_resampler,(unsigned)rate,input[i*channels],input[i*channels+channels-1],output);
  for(unsigned j=0;j<n;j++){
   block[used++]=bt_sample(output[j*2],level);block[used++]=bt_sample(output[j*2+1],level);
   if(used==512){if(bt_send(block,sizeof(block))<0)return -1;used=0;}
  }
 }
 if(used&&bt_send(block,used*sizeof(*block))<0)return -1;
 bt_due+=(uint64_t)frames*1000000/rate;return frames;
}
