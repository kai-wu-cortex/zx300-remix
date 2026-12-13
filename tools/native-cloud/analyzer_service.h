/* SPDX-License-Identifier: MIT
 * Consumer runs on the launcher thread. No PCM is stored in the filesystem.
 * Age, generation and sequence checks prevent a queued prior track appearing.
 */
#include <stdbool.h>
#include "analyzer_dsp.h"
static struct az_meter az;
static struct az_packet az_last;
static uint64_t az_until,az_seen,az_render;
static unsigned az_seen_generation,az_series;
/* Packet loss invalidates DSP integration but is not a track change. Keep
 * the identity across short UI lease expirations without retaining PCM. */
static unsigned az_source_generation,az_source_rate,az_source_epoch;
static bool az_dark;
static bool az_screen_off(void){
    FILE *fp=fopen("/sys/class/leds/lcd-backlight/brightness","r");
    if(!fp)return false;
    int light=-1;
    int n=fscanf(fp,"%d",&light);
    fclose(fp);
    return n==1&&light==0;
}
static void az_drain(void){
    uint64_t t=now();
    if(az_generation!=az_seen_generation||t>=az_until||!native.active||az_dark){
        if(az.rate){memset(&az,0,sizeof(az));memset(&az_last,0,sizeof(az_last));}
        az_seen_generation=az_generation;az_seen=az_render=az_until=0;
        return;
    }
    if(az_fd<0)return;
    for(int i=0;i<64;i++){
        struct az_packet packet;
        ssize_t len=recv(az_fd,&packet,sizeof(packet),MSG_DONTWAIT);
        if(len<=0)break;
        if(len<(ssize_t)offsetof(struct az_packet,data)||packet.frames>AZ_BLOCK||!packet.frames||
           packet.rate<8000||packet.rate>384000||packet.channels<1||packet.channels>8||
           (size_t)len!=offsetof(struct az_packet,data)+packet.frames*2*sizeof(int32_t))continue;
        uint64_t received=now();
        if(packet.sent_ms>received||received-packet.sent_ms>350)continue;
        if(az_source_generation!=az_generation||az_source_rate!=packet.rate||az_source_epoch!=packet.epoch){
            az_source_generation=az_generation;az_source_rate=packet.rate;az_source_epoch=packet.epoch;
            az_series++;
        }
        if(packet.rate!=az.rate||az_last.epoch!=packet.epoch||packet.seq!=az_last.seq+1){
            az_init(&az,packet.rate);az_render=0;
        }
        for(unsigned k=0;k<packet.frames;k++)
            az_push(&az,packet.data[2*k]/2147483648.f,packet.data[2*k+1]/2147483648.f,packet.channels);
        memcpy(&az_last,&packet,offsetof(struct az_packet,data));az_seen=packet.sent_ms;
    }
}
/* Whole-device CPU, not a claim about decoder-specific usage. */
static int az_cpu(void){
    static unsigned long long prev,busy_prev;
    unsigned long long u,n,s,idle,wait,irq,soft;
    FILE *fp=fopen("/proc/stat","r");if(!fp)return -1;
    int r=fscanf(fp,"cpu %llu %llu %llu %llu %llu %llu %llu",&u,&n,&s,&idle,&wait,&irq,&soft);
    fclose(fp);if(r!=7)return -1;
    unsigned long long busy=u+n+s+irq+soft,total=busy+idle+wait;
    int percent=prev&&total>prev&&busy>=busy_prev?(int)((busy-busy_prev)*100/(total-prev)):-1;
    prev=total;busy_prev=busy;return percent;
}
/* Small authenticated health response is also usable in Sony-only mode.
 * Older kernels lack MemAvailable. Exclude shared pages from file cache. */
static long az_available(FILE *fp){
    char line[144];long avail=-1,free_k=-1,file=0,shared=0,inactive=-1,dirty=0,writeback=0;
    while(fgets(line,sizeof(line),fp)){
        if(sscanf(line,"MemAvailable: %ld",&avail)==1)break;
        if(sscanf(line,"MemFree: %ld",&free_k)==1)continue;
        if(sscanf(line,"Cached: %ld",&file)==1)continue;
        if(sscanf(line,"Inactive(file): %ld",&inactive)==1)continue;
        if(sscanf(line,"Dirty: %ld",&dirty)==1)continue;
        if(sscanf(line,"Writeback: %ld",&writeback)==1)continue;
        (void)sscanf(line,"Shmem: %ld",&shared);
    }
    if(avail>=0||free_k<0)return avail;
    /* MT8590: don't count active mappings or dirty pages as spare RAM. */
    if(inactive>=0&&inactive<file)file=inactive;
    long clean=file-shared-dirty-writeback;
    return free_k+(clean>0?clean*3/4:0);
}
static int az_pressure(int prior,long kb){
    if(kb<0)return prior;
    if(kb<(prior==2?32:22)*1024)return 2;
    return kb<(prior?46:36)*1024;
}
static char *az_health(void){
    static int mode;
    FILE *fp=fopen("/proc/meminfo","r");
    if(fp){mode=az_pressure(mode,az_available(fp));fclose(fp);}
    az_dark=az_screen_off();
    char reply[80];
    snprintf(reply,sizeof(reply),"{\"pressure\":%d,\"cpu\":%d%s}",mode,az_cpu(),az_dark?",\"dark\":true":"");
    return strdup(reply);
}
/* No per-bin cJSON nodes. Only bounded internally generated integers. */
static void az_array(cJSON *j,const char *key,const int *values,unsigned count){
    char raw[AZ_TRACE*2*6+2];size_t used=1;raw[0]='[';
    for(unsigned i=0;i<count;i++){
        int n=snprintf(raw+used,sizeof(raw)-used,"%s%d",i?",":"",values[i]);
        if(n<1||(size_t)n>=sizeof(raw)-used-1)return;
        used+=(size_t)n;
    }
    raw[used++]=']';raw[used]=0;
    cJSON_AddRawToObject(j,key,raw);
}
enum az_view {AZ_ALL,AZ_SPECTRUM,AZ_STEREO,AZ_SIGNAL};
static char *az_view_report(enum az_view page){
    if(!native.active||az_fd<0||native.player<=0||native.waiting||
       (native.session.pending&(1u<<PB_SEEK)))return strdup("{\"live\":false}");
    if(native.paused||native.buffering||az_dark)return strdup("{\"live\":false,\"gap\":true}");
    az_drain();uint64_t t=now();
    if(!az_until){
        /* Discard datagrams left at lease expiry before requesting a fresh window. */
        char drop;
        for(int i=0;i<256&&recv(az_fd,&drop,1,MSG_DONTWAIT)>0;i++){}
    }
    az_until=t+550;
    (void)send(az_fd,&az_until,sizeof(az_until),MSG_DONTWAIT|MSG_NOSIGNAL);
    if(!az_seen||az_seen>t||t-az_seen>350||az.filled<AZ_N)return strdup("{\"live\":false,\"gap\":true}");
    if(!az_render||t-az_render>=40){az_snapshot(&az);az_render=t;}
    cJSON *j=cJSON_CreateObject();if(!j)return NULL;
    cJSON_AddBoolToObject(j,"live",1);
    cJSON_AddNumberToObject(j,"series",az_series);
    cJSON_AddNumberToObject(j,"seq",az_last.seq);
    cJSON_AddNumberToObject(j,"stamp",(double)az_seen);
    if(page==AZ_ALL||page==AZ_SPECTRUM)az_array(j,"water",az.water,218);
    cJSON_AddStringToObject(j,"format",az_last.flac?"FLAC":"MP3");
    cJSON_AddStringToObject(j,"output",native_output());
    cJSON_AddNumberToObject(j,"rate",az.rate);cJSON_AddNumberToObject(j,"bits",az_last.bits);
    if(az_last.kbps)cJSON_AddNumberToObject(j,"kbps",az_last.kbps);
    if(page==AZ_ALL||page==AZ_SIGNAL){
        int cpu=az_cpu();if(cpu>=0&&cpu<=100)cJSON_AddNumberToObject(j,"cpu",cpu);
    }
    if(!native_wireless_audio())cJSON_AddNumberToObject(j,"drops",az_last.drops);
    if(!native.offline&&native.total&&native.received<=native.total){
        int duration=nint(native_song(),"duration");
        if(duration>0){
            double ahead=(double)duration*native.received/native.total-native.elapsed;
            if(ahead>=0)cJSON_AddNumberToObject(j,"buffer",ahead/1000);
        }
    }
    for(int c=0;c<2;c++){
        int bars[AZ_BANDS];
        for(int i=0;i<AZ_BANDS;i++)bars[i]=(int)roundf(az.bands[c][i]);
        if(page==AZ_ALL||page==AZ_SPECTRUM)az_array(j,c?"right":"left",bars,AZ_BANDS);
        cJSON_AddNumberToObject(j,c?"rdb":"ldb",az.level[c]);
    }
    if(page==AZ_ALL||page==AZ_STEREO){
        int trace[AZ_TRACE*2];
        for(int i=0;i<AZ_TRACE*2;i++)trace[i]=az.trace[i];
        az_array(j,"trace",trace,AZ_TRACE*2);
    }
    if(az.valid&&az_last.channels>1){
        cJSON_AddNumberToObject(j,"corr",az.corr);cJSON_AddNumberToObject(j,"width",az.width);
    }
    if(az.ticks>=40&&az.lufs>-100)cJSON_AddNumberToObject(j,"lufs",az.lufs);
    if(az.ticks&&az.dbtp>-100)cJSON_AddNumberToObject(j,"peak",az.dbtp);
    if(az.bpm){
        cJSON_AddNumberToObject(j,"bpm",az.bpm);
        float recent=0,base=0;
        for(unsigned i=0;i<100;i++){
            float v=az.onset[(az.ticks-1-i)%AZ_TICKS];
            if(i<12&&v>recent)recent=v;
            base+=v;
        }
        cJSON_AddBoolToObject(j,"beat",recent>0.001f&&recent>base*.04f);
    }
    if(az.key>=0)cJSON_AddNumberToObject(j,"key",az.key);
    char *payload=cJSON_PrintUnformatted(j);cJSON_Delete(j);return payload;
}
static char *az_report(void){return az_view_report(AZ_ALL);}
