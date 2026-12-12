/* SPDX-License-Identifier: MIT
 * Consumer runs on the launcher thread. No PCM is stored in the filesystem.
 * Age, generation and sequence checks prevent a queued prior track appearing.
 */
#include "analyzer_dsp.h"
static struct az_meter az;
static struct az_packet az_last;
static uint64_t az_until,az_seen,az_render;
static unsigned az_seen_generation,az_series;
static void az_drain(void){
    uint64_t t=now();
    if(az_generation!=az_seen_generation||t>=az_until||!native.active){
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
        if(packet.rate!=az.rate||az_last.epoch!=packet.epoch||packet.seq!=az_last.seq+1){
            az_init(&az,packet.rate);az_render=0;az_series++;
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
static char *az_report(void){
    if(!native.active||az_fd<0||native.player<=0||native.paused||native.buffering||native.waiting||
       (native.session.pending&(1u<<PB_SEEK)))return strdup("{\"live\":false}");
    az_drain();uint64_t t=now();
    if(!az_until){
        /* Discard datagrams left at lease expiry before requesting a fresh window. */
        char drop;
        for(int i=0;i<256&&recv(az_fd,&drop,1,MSG_DONTWAIT)>0;i++){}
    }
    az_until=t+550;
    (void)send(az_fd,&az_until,sizeof(az_until),MSG_DONTWAIT|MSG_NOSIGNAL);
    if(!az_seen||t-az_seen>350||az.filled<AZ_N)return strdup("{\"live\":false}");
    if(!az_render||t-az_render>=90){az_snapshot(&az);az_render=t;}
    cJSON *j=cJSON_CreateObject();if(!j)return NULL;
    cJSON_AddBoolToObject(j,"live",1);
    cJSON_AddNumberToObject(j,"series",az_series);
    cJSON_AddNumberToObject(j,"seq",az_last.seq);
    cJSON_AddNumberToObject(j,"stamp",(double)az_seen);
    cJSON_AddItemToObject(j,"water",cJSON_CreateIntArray(az.water,218));
    cJSON_AddStringToObject(j,"format",az_last.flac?"FLAC":"MP3");
    cJSON_AddStringToObject(j,"output",native_output());
    cJSON_AddNumberToObject(j,"rate",az.rate);cJSON_AddNumberToObject(j,"bits",az_last.bits);
    if(az_last.kbps)cJSON_AddNumberToObject(j,"kbps",az_last.kbps);
    int cpu=az_cpu();if(cpu>=0&&cpu<=100)cJSON_AddNumberToObject(j,"cpu",cpu);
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
        cJSON_AddItemToObject(j,c?"right":"left",cJSON_CreateIntArray(bars,AZ_BANDS));
        cJSON_AddNumberToObject(j,c?"rdb":"ldb",az.level[c]);
    }
    int trace[AZ_TRACE*2];
    for(int i=0;i<AZ_TRACE*2;i++)trace[i]=az.trace[i];
    cJSON_AddItemToObject(j,"trace",cJSON_CreateIntArray(trace,AZ_TRACE*2));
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
