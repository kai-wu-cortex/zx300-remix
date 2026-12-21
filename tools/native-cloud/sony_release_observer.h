/* SPDX-License-Identifier: MIT. Explicit GET only: no per-frame proc reads.
 * Uses the existing release predicates, with independent fail-closed I/O
 * validation. Does not mutate sony_exit, decoder or playback ownership. */
#ifndef ZX_SONY_RELEASE_OBSERVER_H
#define ZX_SONY_RELEASE_OBSERVER_H
#include "sony_release_observation.h"
enum { SR_AUDIO_UNKNOWN=0,SR_AUDIO_CLEAR=1,SR_AUDIO_BUSY=2 };
static bool sr_audio_number(const char *text,unsigned base,uint64_t limit,uint64_t *out){
 if(!text||!*text)return false;uint64_t value=0;
 for(const char *p=text;*p;p++){
  unsigned digit=*p>='0'&&*p<='9'?(unsigned)(*p-'0'):
                 *p>='a'&&*p<='f'?(unsigned)(*p-'a'+10):
                 *p>='A'&&*p<='F'?(unsigned)(*p-'A'+10):99u;
  if(digit>=base||value>(limit-digit)/base||digit>limit)return false;
  value=value*base+digit;
 }
 *out=value;return true;
}
static unsigned sr_audio_observe(void){
 FILE *f=fopen("/proc/net/unix","r");if(!f)return SR_AUDIO_UNKNOWN;
 char row[512];unsigned lines=0;bool busy=false,bad=false;
 while(fgets(row,sizeof(row),f)){
  if(++lines>4096||!strchr(row,'\n')){bad=true;break;}
  if(lines==1){
   if(strncmp(row,"Num",3)||!strstr(row,"RefCount")||!strstr(row,"Protocol")||!strstr(row,"Inode"))bad=true;
   if(bad)break;
   continue;
  }
  char addr[40],ref[40],protocol[40],flags[40],kind[40],status[40],inode[40],path[160],extra[2];
  uint64_t ignored,type,state;
  int fields=sscanf(row,"%39s %39s %39s %39s %39s %39s %39s %159s %1s",addr,ref,protocol,flags,kind,status,inode,path,extra);
  if(fields<7||fields>8){bad=true;break;}
  size_t address_len=strlen(addr);
  if(address_len<2||address_len>17||addr[address_len-1]!=':'){bad=true;break;}
  addr[address_len-1]=0;
  if(!sr_audio_number(addr,16,UINT64_MAX,&ignored)||!sr_audio_number(ref,16,UINT32_MAX,&ignored)||
     !sr_audio_number(protocol,16,UINT32_MAX,&ignored)||!sr_audio_number(flags,16,UINT32_MAX,&ignored)||
     !sr_audio_number(kind,16,UINT16_MAX,&type)||!sr_audio_number(status,16,UINT8_MAX,&state)||
     !sr_audio_number(inode,10,UINT64_MAX,&ignored)){bad=true;break;}
  if(fields==8&&
     type==1&&state==3&&!strcmp(path,"@pst::services::bttransmitterservice"))busy=true;
 }
 if(!lines||ferror(f))bad=true;
 if(fclose(f))bad=true;
 if(bad)return SR_AUDIO_UNKNOWN;
 if(busy)return SR_AUDIO_BUSY;
 bool found=false;
 for(int i=0;i<8;i++){
  char path[96],line[48];snprintf(path,sizeof(path),"/proc/asound/card0/pcm%dp/sub0/status",i);
  f=fopen(path,"r");if(!f){if(i<6||errno!=ENOENT)return SR_AUDIO_UNKNOWN;continue;}
  found=true;bool read_ok=fgets(line,sizeof(line),f)!=NULL;
  bool error=ferror(f)!=0;int close_error=fclose(f);
  if(!read_ok||error||close_error)return SR_AUDIO_UNKNOWN;
  if(strcmp(line,"closed\n"))return SR_AUDIO_BUSY;
 }
 return found?SR_AUDIO_CLEAR:SR_AUDIO_UNKNOWN;
}
static struct sr_history sr_release_history;
static bool sr_clock_read(uint64_t *value){
 struct timespec t;
 if(clock_gettime(CLOCK_MONOTONIC,&t)||t.tv_sec<0||t.tv_nsec<0||t.tv_nsec>=1000000000||
    (uint64_t)t.tv_sec>UINT64_MAX/1000-1)return false;
 *value=(uint64_t)t.tv_sec*1000+(uint64_t)t.tv_nsec/1000000;return true;
}
static char *sony_release_observer_json(bool ui_unavailable){
 uint64_t begin=0,end=0;bool clock_known=sr_clock_read(&begin);
 uint32_t generation=sr_keys.generation,facts=0;
 bool known=sr_keys_known();
 if(known)facts|=SR_KEYS_KNOWN;
 if(known&&!sr_keys.keys->grabbed&&!sr_keys.keys->passing_power)facts|=SR_KEYS_RELEASED;
 if(!native.active)facts|=SR_INACTIVE;
 if(!native.player)facts|=SR_PLAYER_ABSENT;
 if(decoder_power_detached())facts|=SR_DECODER_DETACHED;
 if(!native.pcm4_open)facts|=SR_PCM_CLOSED;
 if(!decoder_power_pending())facts|=SR_POWER_CLEAR;
 bool barrier_audio_idle=audio_idle_checked(true);
 unsigned audio=sr_audio_observe();
 if(barrier_audio_idle&&audio==SR_AUDIO_CLEAR)facts|=SR_AUDIO_IDLE;
 if(!sr_clock_read(&end))clock_known=false;
 struct sr_observation o=sr_observe(&sr_release_history,generation,facts,begin,end);
 if(ui_unavailable||!clock_known||audio==SR_AUDIO_UNKNOWN){
  o.valid=false;o.released=false;sr_release_history.stable=false;
 }
 cJSON *j=cJSON_CreateObject();if(!j)return NULL;
#define N(k,x) do{if(!cJSON_AddNumberToObject(j,k,(double)(x)))goto failed;}while(0)
#define B(k,x) do{if(!cJSON_AddBoolToObject(j,k,(x)))goto failed;}while(0)
 N("schema",1);N("generation",o.generation);N("sequence",o.sequence);
 N("observedAtMs",o.observed_at);N("validForMs",SR_FRESH_MS);N("stableMs",o.stable_ms);
 B("clockKnown",clock_known);B("timeOrdered",clock_known&&end>=begin);
 if(clock_known&&end>=begin)N("sampleDurationMs",end-begin);
 B("valid",o.valid);B("released",o.released);
 B("uiUnavailable",ui_unavailable);
 B("keysKnown",facts&SR_KEYS_KNOWN);B("keysReleased",facts&SR_KEYS_RELEASED);
 B("nativeInactive",facts&SR_INACTIVE);B("playerAbsent",facts&SR_PLAYER_ABSENT);
 B("decoderDetached",facts&SR_DECODER_DETACHED);B("pcmClosed",facts&SR_PCM_CLOSED);
 B("powerClear",facts&SR_POWER_CLEAR);B("audioIdle",facts&SR_AUDIO_IDLE);
 B("barrierAudioIdle",barrier_audio_idle);N("audioObservation",audio);
 B("exitBarrierPending",sony_exit.pending);
#undef N
#undef B
 char *result=cJSON_PrintUnformatted(j);cJSON_Delete(j);return result;
failed:cJSON_Delete(j);return NULL;
}
#endif
