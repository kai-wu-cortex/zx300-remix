/* SPDX-License-Identifier: MIT
 * Independent progressive MP3/FLAC player. No Rockbox runtime or framebuffer.
 * stdin: pause 0|1, seek MS, volume 0..120, stop. stdout: bounded JSON state.
 */
#define _GNU_SOURCE
#include <alsa/asoundlib.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#define MINIMP3_IMPLEMENTATION
#define MINIMP3_ONLY_MP3
#include "vendor/minimp3.h"
/* Streaming only: this player feeds dr_flac through pread callbacks clamped to
 * the bytes the downloader has already written. drflac_open_file() would read
 * past a sparse, still-growing cache file. */
#define DR_FLAC_IMPLEMENTATION
#define DR_FLAC_NO_STDIO
#define DR_FLAC_NO_OGG
#include "vendor/dr_flac.h"
static volatile sig_atomic_t stopping;
static void stop(int sig){(void)sig;stopping=1;}
static uint64_t clock_ms(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
#include "sony_bt_pcm.h"
#include "pan_bt_pcm.h"
static bool bluetooth,pan_bluetooth,balanced;
static snd_ctl_t *ctl;
static snd_pcm_t *pcm;
static struct saved {const char *name;snd_ctl_elem_value_t *value;} saved[]={
 {"master volume",NULL},{"master gain",NULL},{"analog playback mute",NULL},
 {"analog input device",NULL},{"output device",NULL},{"headphone amp",NULL},
 {"playback mute",NULL},{"digital playback mute",NULL},{"headphone mute",NULL}};
static int volume;
static int control(const char *name,long value,const char *item,bool maximum){
 snd_ctl_elem_info_t *info;snd_ctl_elem_info_alloca(&info);
 snd_ctl_elem_info_set_interface(info,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_info_set_name(info,name);
 if(snd_ctl_elem_info(ctl,info)<0)return -1;
 snd_ctl_elem_type_t type=snd_ctl_elem_info_get_type(info);unsigned count=snd_ctl_elem_info_get_count(info);
 if(count!=1)return -1;
 if(item){
  if(type!=SND_CTL_ELEM_TYPE_ENUMERATED)return -1;
  unsigned n=snd_ctl_elem_info_get_items(info),i;
  for(i=0;i<n;i++){snd_ctl_elem_info_set_item(info,i);if(snd_ctl_elem_info(ctl,info)<0)return -1;if(!strcmp(item,snd_ctl_elem_info_get_item_name(info)))break;}
  if(i==n)return -1;value=i;
 }else if(type==SND_CTL_ELEM_TYPE_INTEGER){
  long lo=snd_ctl_elem_info_get_min(info),hi=snd_ctl_elem_info_get_max(info);
  if(maximum)value=hi;if(value<lo||value>hi)return -1;
 }else if(type!=SND_CTL_ELEM_TYPE_BOOLEAN)return -1;
 snd_ctl_elem_value_t *v;snd_ctl_elem_value_alloca(&v);snd_ctl_elem_value_set_interface(v,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_value_set_name(v,name);
 if(type==SND_CTL_ELEM_TYPE_ENUMERATED)snd_ctl_elem_value_set_enumerated(v,0,value);
 else if(type==SND_CTL_ELEM_TYPE_BOOLEAN)snd_ctl_elem_value_set_boolean(v,0,value);
 else snd_ctl_elem_value_set_integer(v,0,value);
 return snd_ctl_elem_write(ctl,v);
}
static int route(void){
 if(snd_ctl_open(&ctl,"hw:0",0)<0)return -1;
 for(unsigned i=0;i<sizeof(saved)/sizeof(saved[0]);i++){
  if(snd_ctl_elem_value_malloc(&saved[i].value)<0)return -1;
  snd_ctl_elem_value_set_interface(saved[i].value,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_value_set_name(saved[i].value,saved[i].name);
  if(snd_ctl_elem_read(ctl,saved[i].value)<0){snd_ctl_elem_value_free(saved[i].value);saved[i].value=NULL;if(i>=7)continue;fprintf(stderr,"missing mixer: %s\n",saved[i].name);return -1;}
 }
 if(control("master volume",0,NULL,false)<0)return -1;
 if(control("master gain",0,NULL,true)<0 || control("analog playback mute",1,NULL,false)<0 ||
    control("analog input device",0,"off",false)<0 || control("output device",0,"headphone",false)<0 ||
    control("headphone amp",0,balanced?"smaster-btl":"smaster-se",false)<0 || control("playback mute",0,NULL,false)<0 ||
    (saved[7].value&&control("digital playback mute",0,NULL,false)<0) || (saved[8].value&&control("headphone mute",0,NULL,false)<0))return -1;
 return control("master volume",volume,NULL,false);
}
static void restore(void){
 bt_close();
 if(pcm){snd_pcm_drop(pcm);snd_pcm_close(pcm);pcm=NULL;}
 if(ctl){
  (void)control("master volume",0,NULL,false);
  for(int i=(int)(sizeof(saved)/sizeof(saved[0]))-1;i>=0;i--)if(saved[i].value){snd_ctl_elem_write(ctl,saved[i].value);snd_ctl_elem_value_free(saved[i].value);saved[i].value=NULL;}
  snd_ctl_close(ctl);ctl=NULL;
 }
}
static int open_pcm(int rate,int channels,int bits){
 int opened=snd_pcm_open(&pcm,"hw:0,0",SND_PCM_STREAM_PLAYBACK,SND_PCM_NONBLOCK);if(opened<0){fprintf(stderr,"PCM open: %s\n",snd_strerror(opened));return -1;}
 /* Raw hardware, no external ALSA plugin or default-device dependency.
  * 16-bit sources stay S16_LE. Anything deeper than 16 bits uses a 32-bit
  * container with the sample left-justified, which is what the hardware
  * renderer expects for 24-bit material. */
 snd_pcm_format_t format=bits>16?SND_PCM_FORMAT_S32_LE:SND_PCM_FORMAT_S16_LE;
 int r=snd_pcm_set_params(pcm,format,SND_PCM_ACCESS_RW_INTERLEAVED,channels,rate,0,120000);
 if(r<0){fprintf(stderr,"PCM params: %s (%d Hz, %d channels, %d bit)\n",snd_strerror(r),rate,channels,bits);snd_pcm_close(pcm);pcm=NULL;}return r;
}
static int available(const char *path,unsigned long *bytes,unsigned long *total){
 char p[512];snprintf(p,sizeof(p),"%s.state",path);FILE *f=fopen(p,"r");int status=-1;
 if(!f)return -1;int n=fscanf(f,"%lu %lu %d",bytes,total,&status);fclose(f);
 if(n!=3||*bytes>*total||*total>32u*1024u*1024u)return -1;return status;
}

/* ---------------- FLAC: progressive-safe streaming decoder ----------------
 * dr_flac cannot resume a half-delivered frame: a truncated read looks like a
 * CRC failure and the decoder state is gone. So the read callback is clamped
 * to the bytes the downloader has written, and decoding only starts once
 * FLAC_LOOKAHEAD bytes exist past the decoder's read cursor. That keeps
 * streaming behaviour without ever handing dr_flac a partial frame. */
#define FLAC_LOOKAHEAD (256u*1024u)
/* drflac_open() must read STREAMINFO and the metadata chain in one go. */
#define FLAC_OPEN_MIN (64u*1024u)
/* Matches MINIMP3_MAX_SAMPLES_PER_FRAME/2 so the Bluetooth transports, which
 * cap frames at that value, keep working unchanged for FLAC. */
#define FLAC_CHUNK_FRAMES 1152

struct flac_io {int fd;const unsigned long *received;uint64_t pos;};
static size_t flac_on_read(void *user,void *out,size_t bytes){
 struct flac_io *io=user;
 uint64_t limit=*io->received;
 if(io->pos>=limit)return 0;
 uint64_t room=limit-io->pos;
 if(bytes>room)bytes=(size_t)room;
 ssize_t n=pread(io->fd,out,bytes,(off_t)io->pos);
 if(n<=0)return 0;
 io->pos+=(uint64_t)n;return (size_t)n;
}
static drflac_bool32 flac_on_seek(void *user,int offset,drflac_seek_origin origin){
 struct flac_io *io=user;
 int64_t base=origin==DRFLAC_SEEK_SET?0:(origin==DRFLAC_SEEK_CUR?(int64_t)io->pos:-1);
 if(base<0)return DRFLAC_FALSE;
 int64_t target=base+offset;
 if(target<0)return DRFLAC_FALSE;
 io->pos=(uint64_t)target;return DRFLAC_TRUE;
}
static drflac_bool32 flac_on_tell(void *user,drflac_int64 *cursor){struct flac_io *io=user;*cursor=(drflac_int64)io->pos;return DRFLAC_TRUE;}

/* Largest rate the hardware renderer accepts. FLAC legitimately reaches
 * 192 kHz; MP3 never exceeds 48 kHz so the old cap only ever rejected FLAC. */
#define MAX_RATE 192000
#define MIN_RATE 8000
/* 16-bit sources are written as S16_LE; deeper sources as left-justified S32_LE. */
static int alsa_bits_for(int source_bits){return source_bits>16?32:16;}

/* Returns the offset of the first audio byte, or (uint64_t)-1 when the stream
 * is neither MP3 nor FLAC. FLAC may legally carry a leading ID3v2 tag. */
static uint64_t probe_audio_start(int fd,bool *is_flac){
 unsigned char magic[4];
 if(pread(fd,magic,4,0)!=4)return (uint64_t)-1;
 if(!memcmp(magic,"fLaC",4)){*is_flac=true;return 0;}
 uint64_t id3=0;
 if(!memcmp(magic,"ID3",3)){
  unsigned char size[4];if(pread(fd,size,4,6)!=4)return (uint64_t)-1;
  /* Reject syncsafe sizes with the high bit set: they are not valid ID3v2. */
  if((size[0]|size[1]|size[2]|size[3])&128)return (uint64_t)-1;
  id3=10+((uint64_t)size[0]<<21)+((uint64_t)size[1]<<14)+((uint64_t)size[2]<<7)+size[3];
  if(pread(fd,magic,4,(off_t)id3)!=4)return (uint64_t)-1;
  if(!memcmp(magic,"fLaC",4)){*is_flac=true;return id3;}
 }
 *is_flac=false;return id3;
}
int main(int argc,char **argv){
 if(argc!=3&&argc!=4)return 2;
 if(argc==4){balanced=!strcmp(argv[3],"balanced");pan_bluetooth=!strcmp(argv[3],"pan-bluetooth");bluetooth=pan_bluetooth||!strcmp(argv[3],"sony-bluetooth");if(!balanced&&!bluetooth)return 2;}
 char *end;long v=strtol(argv[2],&end,10);if(*end||v<0||v>120)return 2;volume=v;
 const char *path=argv[1];const char *prefix="/contents/.astrapod-zx300/cloud/stream-";
 const char *offline="/contents/.astrapod-zx300/cloud/offline/";
 /* Cached songs keep their container extension so the decoder can be chosen
  * before any byte is read. */
 bool local=false;if(!strncmp(path,offline,strlen(offline))){
  const char*id=path+strlen(offline);size_t n=strspn(id,"0123456789");
  local=n>0&&n<=18&&(!strcmp(id+n,".mp3")||!strcmp(id+n,".flac"));
 }
 if((!local&&strncmp(path,prefix,strlen(prefix)))||strstr(path,"..")||strlen(path)>450)return 2;
 pid_t parent=getppid();if(parent==1||prctl(PR_SET_PDEATHSIG,SIGTERM)||getppid()!=parent)return 2;
 signal(SIGTERM,stop);signal(SIGINT,stop);signal(SIGPIPE,stop);setvbuf(stdout,NULL,_IOLBF,0);
 int fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);if(fd<0)return 2;
 fcntl(0,F_SETFL,fcntl(0,F_GETFL)|O_NONBLOCK);
 bool paused=false;unsigned long received=0,total=0;uint64_t offset=0,samples=0,last=0,seek_ms=0;
 int rate=0,channels=0,bits=16,failed=0;char command[256];size_t commands=0,buffered=0;
 unsigned char buffer[65536];mp3dec_t decoder;mp3dec_init(&decoder);mp3d_sample_t output[MINIMP3_MAX_SAMPLES_PER_FRAME];
 /* Skip validated ID3 metadata; never decode unreceived sparse bytes.
  * A freshly created cache file may not have its first bytes on disk yet, so
  * an unrecognised header is retried while the download is still running. */
 bool is_flac=false;uint64_t audio_start=(uint64_t)-1;bool probed=false;
 /* Opened lazily: drflac_open() has to parse STREAMINFO and the metadata
  * chain, and none of that is on disk yet while a stream is still being
  * downloaded. Opening it here would always see an empty file. */
 drflac *flac=NULL;drflac_int32 flac_out[FLAC_CHUNK_FRAMES*2];int16_t flac_s16[FLAC_CHUNK_FRAMES*2];
 struct flac_io io={fd,&received,0};
 offset=0;
 while(!stopping){
  char c;while(read(0,&c,1)==1){
   if(c=='\n'){
    command[commands]=0;commands=0;long n;
    if(!strcmp(command,"stop")){stopping=1;break;}
    if(sscanf(command,"pause %ld",&n)==1){paused=n!=0;if(pcm)snd_pcm_drop(pcm);if(bluetooth)bt_close();}
    else if(sscanf(command,"volume %ld",&n)==1 && n>=0&&n<=120){volume=n;if(ctl)control("master volume",volume,NULL,false);}
    else if(sscanf(command,"seek %ld",&n)==1&&n>=0&&n<=86400000){
     seek_ms=n;offset=audio_start;samples=0;buffered=0;mp3dec_init(&decoder);if(pcm)snd_pcm_drop(pcm);if(bluetooth)bt_close();
     if(flac){
      /* Same contract as MP3: rewind to the first audio byte and let the
       * elapsed gate skip forward, so a seek never reads past what has been
       * downloaded. */
      io.pos=audio_start;
      if(!drflac_seek_to_pcm_frame(flac,0)){fprintf(stderr,"player_failure=flac_seek\n");failed=1;break;}
     }
    }
   }else if(commands<sizeof(command)-1)command[commands++]=c;else{stopping=1;break;}
  }
  int status=available(path,&received,&total);if(status<0){fprintf(stderr,"player_failure=cache_state status=%d offset=%llu received=%lu total=%lu\n",status,(unsigned long long)offset,received,total);puts("{\"cacheError\":true}");failed=1;break;}
  if(!probed){
   audio_start=probe_audio_start(fd,&is_flac);
   if(audio_start==(uint64_t)-1){
    /* Header bytes not on disk yet: retry while the download is running. */
    if(status==1){close(fd);return 2;}
    usleep(10000);continue;
   }
   probed=true;offset=audio_start;io.pos=audio_start;
  }
  uint64_t t=clock_ms();
  if(t-last>=250){printf("{\"elapsed\":%llu,\"paused\":%s,\"volume\":%d,\"received\":%lu,\"total\":%lu,\"rate\":%d}\n",(unsigned long long)(seek_ms && (!rate || samples*1000/rate<seek_ms)?seek_ms:(rate?samples*1000/rate:0)),paused?"true":"false",volume,received,total,rate);last=t;}
  if(paused){usleep(10000);continue;}
  /* frames decoded this pass; bt_source is always 16-bit for the Bluetooth
   * transports, pcm_source follows the container the hardware renderer wants. */
  int frames=0;const int16_t *bt_source=NULL;const void *pcm_source=NULL;
  if(is_flac){
   if(!flac){
    /* Wait for the header to land before handing dr_flac anything. */
    if(status==0&&received<FLAC_OPEN_MIN){usleep(10000);continue;}
    io.pos=audio_start;
    flac=drflac_open(flac_on_read,flac_on_seek,flac_on_tell,&io,NULL);
    if(!flac){fprintf(stderr,"player_failure=flac_open\n");failed=1;break;}
    fprintf(stderr,"FLAC %u Hz, %u channels, %u bit\n",flac->sampleRate,flac->channels,flac->bitsPerSample);
   }
   /* Never hand dr_flac a frame that is still partially downloaded. */
   if(status==0&&received<io.pos+FLAC_LOOKAHEAD){usleep(10000);continue;}
   drflac_uint64 got=drflac_read_pcm_frames_s32(flac,FLAC_CHUNK_FRAMES,flac_out);
   if(!got){
    if(status==1)break;
    /* Download still growing: rewind to the last frame we actually consumed
     * and retry once more data has landed. */
    io.pos=audio_start;
    if(!drflac_seek_to_pcm_frame(flac,samples)){fprintf(stderr,"player_failure=flac_resync\n");failed=1;break;}
    usleep(10000);continue;
   }
   frames=(int)got;
   if(flac->channels<1||flac->channels>2||flac->sampleRate<MIN_RATE||flac->sampleRate>MAX_RATE){failed=1;break;}
   if(!rate){rate=(int)flac->sampleRate;channels=flac->channels;bits=flac->bitsPerSample;}
   if(rate!=(int)flac->sampleRate||channels!=flac->channels){
    fprintf(stderr,"player_failure=format_change offset=%llu rate=%d next_rate=%u channels=%d next_channels=%u\n",(unsigned long long)offset,rate,flac->sampleRate,channels,flac->channels);failed=1;break;}
   /* dr_flac left-justifies into 32 bits; Bluetooth needs plain 16-bit. */
   for(int i=0;i<frames*channels;i++)flac_s16[i]=(int16_t)(flac_out[i]>>16);
   bt_source=flac_s16;
   pcm_source=alsa_bits_for(bits)>16?(const void *)flac_out:(const void *)flac_s16;
  }else{
   if(offset+buffered<received && buffered<sizeof(buffer)){
    size_t want=received-offset-buffered;if(want>sizeof(buffer)-buffered)want=sizeof(buffer)-buffered;
    ssize_t n=pread(fd,buffer+buffered,want,offset+buffered);if(n>0)buffered+=n;else if(n<0&&errno!=EINTR){failed=1;break;}
   }
   if(buffered<16384&&status==0){usleep(10000);continue;}
   if(!buffered&&status==1)break;
   mp3dec_frame_info_t info;frames=mp3dec_decode_frame(&decoder,buffer,(int)buffered,output,&info);
   if(info.frame_bytes<=0){if(status==1)break;usleep(10000);continue;}
   if((size_t)info.frame_bytes>buffered){failed=1;break;}
   buffered-=info.frame_bytes;offset+=info.frame_bytes;memmove(buffer,buffer+info.frame_bytes,buffered);
   if(!frames)continue;
   if(info.channels<1||info.channels>2||info.hz<MIN_RATE||info.hz>MAX_RATE){failed=1;break;}
   if(!rate){rate=info.hz;channels=info.channels;bits=16;}
   if(rate!=info.hz||channels!=info.channels){fprintf(stderr,"player_failure=format_change offset=%llu rate=%d next_rate=%d channels=%d next_channels=%d\n",(unsigned long long)offset,rate,info.hz,channels,info.channels);failed=1;break;}
   bt_source=output;pcm_source=output;
  }
  if(samples*1000/rate<seek_ms){samples+=frames;continue;}
  if(bluetooth){
   if(bt_fd<0&&(pan_bluetooth?pan_bt_open():bt_open(rate))<0){fprintf(stderr,"Bluetooth PCM unavailable (rate=%d)\n",rate);if(!stopping&&(pan_bluetooth||rate==44100||rate==48000))puts("{\"transportError\":true}");failed=1;break;}
   int n=pan_bluetooth?pan_bt_write(bt_source,frames,channels,rate,volume):bt_write(bt_source,frames,channels,rate,volume);if(n<0){if(!stopping)puts("{\"transportError\":true}");failed=!stopping;break;}samples+=n;continue;
  }
  if(!pcm){if(route()<0||open_pcm(rate,channels,alsa_bits_for(bits))<0){failed=1;break;}}
  if(snd_pcm_state(pcm)==SND_PCM_STATE_SETUP)snd_pcm_prepare(pcm);
  int written=0;bool wide=alsa_bits_for(bits)>16;
  while(written<frames&&!stopping){
   snd_pcm_sframes_t n=wide
    ?snd_pcm_writei(pcm,(const drflac_int32 *)pcm_source+written*channels,frames-written)
    :snd_pcm_writei(pcm,(const int16_t *)pcm_source+written*channels,frames-written);
   if(n>0){written+=n;samples+=n;}
   else if(n==-EAGAIN){snd_pcm_wait(pcm,20);}
   else if(n==-EPIPE||n==-ESTRPIPE){if(snd_pcm_recover(pcm,n,1)<0){failed=1;stopping=1;}}
   else {failed=1;stopping=1;}
  }
 }
 if(pcm&&!stopping&&!failed){uint64_t deadline=clock_ms()+500;while(!stopping&&clock_ms()<deadline){int r=snd_pcm_drain(pcm);if(r!=-EAGAIN)break;usleep(10000);}}
 if(flac)drflac_close(flac);
 close(fd);restore();printf("{\"ended\":true,\"error\":%s}\n",failed?"true":"false");return failed?1:0;
}
