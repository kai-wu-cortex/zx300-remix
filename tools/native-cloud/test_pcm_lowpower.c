/* SPDX-License-Identifier: MIT. Exercise the actual negotiation with a
 * recording ALSA substitute. No access to the host mixer or /proc. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef int snd_pcm_t,snd_pcm_hw_params_t,snd_pcm_sw_params_t,snd_pcm_format_t;
typedef unsigned long snd_pcm_uframes_t;
enum {SND_PCM_FORMAT_S16_LE=1,SND_PCM_FORMAT_S32_LE=2,SND_PCM_ACCESS_RW_INTERLEAVED=8};
static int count,fail_step,wrong_size,wrong_period,token;
static unsigned got_rate,channels,got_format,threshold,avail;
static snd_pcm_uframes_t got_period,frames;
static int op(int *h,int *p){assert(h&&p==&token);return ++count==fail_step?-77:0;}
#define snd_pcm_hw_params_alloca(a) (*(a)=&token)
#define snd_pcm_sw_params_alloca(a) (*(a)=&token)
#define snd_pcm_hw_params_any op
#define snd_pcm_hw_params_set_access(h,p,x) (assert((x)==8),op(h,p))
#define snd_pcm_hw_params_set_format(h,p,x) (got_format=(x),op(h,p))
#define snd_pcm_hw_params_set_channels(h,p,x) (channels=(x),op(h,p))
#define snd_pcm_hw_params_set_rate(h,p,x,d) (assert(!(d)),got_rate=(x),op(h,p))
#define snd_pcm_hw_params_set_period_size(h,p,x,d) (assert(!(d)),got_period=(x),op(h,p))
#define snd_pcm_hw_params_set_buffer_size(h,p,x) (frames=(x),op(h,p))
#define snd_pcm_hw_params op
#define snd_pcm_get_params(h,n,k) (*(n)=frames+wrong_size,*(k)=got_period+wrong_period,op(h,&token))
#define snd_pcm_sw_params_current op
#define snd_pcm_sw_params_set_start_threshold(h,p,x) (threshold=(x),op(h,p))
#define snd_pcm_sw_params_set_avail_min(h,p,x) (avail=(x),op(h,p))
#define snd_pcm_sw_params op
static const char *id;
static FILE *fake_info(const char *path,const char *mode){
 assert(!strcmp(path,"/proc/asound/card0/pcm4p/info")&&!strcmp(mode,"r"));
 return id?(FILE*)&token:NULL;
}
static char *info_line(char *out,int cap,FILE *f){
 assert(f==(FILE*)&token);
 if(!id)return NULL;
 snprintf(out,cap,"%s",id);id=NULL;
 return out;
}
#define fopen fake_info
#define fgets info_line
#define fclose(f) ((void)(f))
#include "pcm_lowpower.h"
int main(void){
 assert(!lp_device_matches());
 id="id: cxd3778gf-icx-lowpower_test DAI_CXD3778GF_ICX-5\n";
 assert(!lp_device_matches());
 id="id: cxd3778gf-icx-lowpower DAI_CXD3778GF_ICX-4\n";
 assert(lp_device_matches());
 int h=1;
 unsigned rates[]={8000,11025,16000,22050,24000,32000,44100,48000,88200,96000,176400,192000};
 for(unsigned i=0;i<sizeof(rates)/sizeof(rates[0]);i++)for(int bits=1;bits<=2;bits++){
  count=0;
  assert(!lp_configure(&h,rates[i],bits));
  assert(got_rate==rates[i]&&got_format==(unsigned)bits&&channels==2);
  unsigned bytes=got_period*4*bits;
  assert(bytes>=3072&&bytes<=30720&&frames%got_period==0&&frames/got_period>=8);
  assert(frames*4*bits<=2097152&&avail==got_period&&threshold==frames-got_period);
  if(bits==1&&got_rate==44100)assert(got_period==5513&&frames==44104);
  if(bits==1&&got_rate==48000)assert(got_period==6000&&frames==48000);
  if(bits==2&&got_rate==192000)assert(got_period==3840&&frames==96000);
  assert(frames*4*bits<=768000);
 }
 int total=count;assert(total==13);
 for(fail_step=1;fail_step<=total;fail_step++){
  count=0;
  assert(lp_configure(&h,48000,1)==-77&&count==fail_step);
 }
 fail_step=0;count=0;
 assert(lp_configure(&h,7999,1)<0&&lp_configure(&h,192001,1)<0&&lp_configure(&h,48000,3)<0&&!count);
 wrong_size=1;assert(lp_configure(&h,44100,1)<0);
 wrong_size=0;wrong_period=1;assert(lp_configure(&h,48000,2)<0);
 puts("PCM4 identity, 24 format plans, 13 setup failures and readback passed");
 return 0;
}
