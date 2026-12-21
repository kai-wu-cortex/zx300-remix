/* SPDX-License-Identifier: MIT. Optional launcher integration for the Sony
 * 2.02 lab. Requires the matching reader and system-libc++ indexer. Neither
 * helper is included in the normal installation. */
#ifndef ZX_SONY_ONLINE_LAB_H
#define ZX_SONY_ONLINE_LAB_H
#include "sony_catalog_controller.h"
#include "sony_online_clock.h"
#include "sony_online_diagnostics.h"
#include "sony_reader_identity.h"
#include "sony_stream_probe.h"
#include <sys/statfs.h>
#define SC_READER BASE "/network/sony-stream-catalog-reader"
#define SC_INDEXER BASE "/network/sony-catalog-indexer"
static struct {
    struct sc_control control;
    struct sc_play_clock clock;
    char id[19],path[512],announcement[96];
    uint64_t began,idle,deadline,granted;
    uint64_t step_at,clean_at;
    unsigned step;
    unsigned index,revision,duration;
    int jack;
    bool balanced,stopping,quarantine,offline,fixed;
} online;
static struct so_diagnostic online_diagnostic;
static void online_diagnostic_capture(uint32_t result,bool terminal){
    online_diagnostic.reader=online.control.pipe.diagnostic;
    online_diagnostic.indexer=online.control.diagnostic;
    online_diagnostic.observed_at=now();
    online_diagnostic.stopping=online.stopping;
    online_diagnostic.stop_pending=online.control.pipe.stop_pending;
    online_diagnostic.quarantined=online.quarantine;
    if(result==SP_CLEAN||result==SP_FAILED)online_diagnostic.result=result;
    if(terminal)online_diagnostic.terminal=true;
}
/* Reservation lifetime includes drain and quarantine. stopping revokes new
 * grants, but Sony may still hold a reader fd and the indexer may be exiting.
 * Keep ticking and reject replacement playback until CLEAN clears began;
 * failure retains the reservation for independent teardown verification. */
static bool online_busy(void){return online.began!=0;}
/* Sony 2.02 uses a shared MediaStoreService/PlayerService process. Generic
 * inherited comm names remain shared. An active PCM is never a role label. */
static unsigned online_reader(uint32_t tid,uint32_t *group,uint64_t *incarnation){
    char path[64],status[2048],name[32];
    struct stat before,after;
    snprintf(path,sizeof(path),"/proc/%u",tid);
    if(stat(path,&before)||!before.st_ino||!ss_sony_group(tid))return ZX_SONY_UNKNOWN;
    snprintf(path,sizeof(path),"/proc/%u/status",tid);
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0)return ZX_SONY_UNKNOWN;
    ssize_t n=read(fd,status,sizeof(status)-1);close(fd);
    if(n<=0)return ZX_SONY_UNKNOWN;
    status[n]=0;
    const char *tg=strstr(status,"\nTgid:");
    unsigned pid=0;
    if(!tg||sscanf(tg,"\nTgid: %u",&pid)!=1||pid<2||!ss_sony_group(pid))return ZX_SONY_UNKNOWN;
    snprintf(path,sizeof(path),"/proc/%u/task/%u/comm",pid,tid);
    native_line(path,name,sizeof(name));
    snprintf(path,sizeof(path),"/proc/%u",tid);
    if(stat(path,&after)||after.st_ino!=before.st_ino||after.st_dev!=before.st_dev)return ZX_SONY_UNKNOWN;
    *group=pid;*incarnation=before.st_ino;
    if(!strcmp(name,"PlayerService"))return ZX_SONY_PLAYER;
    if(!strcmp(name,"MediaScanner"))return ZX_SONY_SCANNER;
    if(!strcmp(name,"MediaStoreServi"))return ZX_SONY_SHARED_TASK;
    return ZX_SONY_SHARED;
}
static bool online_storage(void){
    struct statfs fs;
    char link[32]={0},lun;
    int fd=open("/sys/class/android_usb/android0/f_mass_storage/lun/file",O_RDONLY|O_CLOEXEC);
    if(fd<0)return false;
    ssize_t n=read(fd,&lun,1);close(fd);
    return (n==0||(n==1&&lun=='\n'))&&readlink("/data/mnt/internal",link,sizeof(link))==9&&
           !strcmp(link,"/contents")&&!statfs("/contents",&fs)&&fs.f_type==0x4d44;
}
static bool online_selection(void){
    return online_busy()&&native.active&&native.offline==online.offline&&
           native.waiting&&!native.paused&&!native.player&&!native.pcm4_open&&
           !native.clearing&&!batch.running&&!native.stream_failed&&!native.download_recovering&&
           !native.output_resume&&!native_wireless_audio()&&native_balanced()==online.balanced&&
           native.index>=0&&(unsigned)native.index==online.index&&native.queue_revision==online.revision&&
           !strcmp(online.id,nstr(native_song(),"id"))&&!strcmp(online.path,native.stream_path)&&
           online.jack>0&&sony_jack_kind(online.balanced)==online.jack&&online_storage();
}
static bool online_current(void){return !online.stopping&&online_selection();}
static bool online_released(void){
    return ZX_SONY_KEYS_RELEASED&&!decoder_power_pending()&&audio_idle_checked(true);
}
static bool online_cacheable(void){
    return !online.quarantine&&sc_live_slot(&online.control.slot)&&online_current();
}
static bool online_prefetch_position(unsigned *position,int *duration){
    if(online.quarantine||online.stopping||
       !sc_clock_prefetch(&online.clock,&online.control.slot,now(),position))return false;
    *duration=(int)online.control.slot.duration;
    return true;
}
/* Cache keys are resolved locally, including RX2-SD. Never expose the
 * library path to the client, or use the producer's file size as proof. */
static int online_final_fd(void){
    unsigned bytes=0,total=0;
    if(native.stream.pid||native.stream_failed||
       native_stream_progress(online.path,&bytes,&total)!=1||!total||bytes!=total||total!=native.total)return -1;
    if(online.offline){
        char key[512];
        if(!cache_ready(online.id,key,sizeof(key))||strcmp(key,online.path))return -1;
        return library_open(key);
    }
    return cache_open(online.path);
}
static bool online_final_match(void){
    struct sp_parent *p=&online.control.pipe;
    if(!p->active||native.total!=online.control.current.source.grant.total)return false;
    int fd=online_final_fd();
    if(fd<0)return false;
    uint64_t dev,ino,other_dev,other_ino;
    struct stat st;
    bool same=sony_feed_identity(fd,&dev,&ino)&&sony_feed_identity(p->pin,&other_dev,&other_ino)&&
              dev==other_dev&&ino==other_ino&&!fstat(fd,&st)&&(uint64_t)st.st_size==native.total;
    close(fd);return same;
}
static bool online_grant_safe(void){
    if(online_current()&&online_released()&&online.control.pipe.armed&&
       (online.control.pipe.finalized?online_final_match():(native.stream.pid>0&&
        native.stream.pid==online.control.current.source.producer_pid)))return true;
    if(online_busy()&&!online.control.slot.consumed)online.control.slot.revoked=true;
    return false;
}
static bool online_begin(int progress){
    if(online_busy())return true;
    if(!native.stock_wired||native.player||native.start_seek||native.elapsed||
       native_wireless_audio()||batch.running||native.clearing)return false;
    if(native.paused)return true;
    /* All bytes may be present before the digest and worker exit. Neither
     * the full-file nor the partial decoder should start in this interval. */
    if(native.stream.pid>0&&(progress==1||(progress==0&&native.total&&native.received==native.total)))
        return true;
    bool fixed=progress==1&&!native.stream.pid&&native.received==native.total&&native.total>16384;
    if(!fixed&&(progress!=0||native.offline||native.stream.pid<=1||native.received>=native.total)){
        native_decoder_failure("未能确认完整音频或分片来源，请重新选歌");return true;
    }
    if(!fixed){
        /* Wait in the normal download loop: it still reaps the producer,
         * handles cancellation and applies its no-progress watchdog. */
        if(native.received<native.start.header_need)return true;
        uint32_t need=sp_header_need(native.stream_path,native.total);
        if(need==UINT32_MAX){
            native_decoder_failure("无法核实音频头，请检查音源格式");return true;
        }
        native.start.header_need=need;
        if(need)return true;
    }
    const char *id=nstr(native_song(),"id");
    int duration=nint(native_song(),"duration");
    if(!native_id(id)||strlen(id)>18||strlen(native.stream_path)>=sizeof(online.path)||
       duration<0||duration>86400000||!online_storage()||!audio_idle_checked(true)||
       access(SC_READER,X_OK)||access(SC_INDEXER,X_OK)){
        native_decoder_failure("Sony 在线组件或输出未就绪");return true;
    }
    memset(&online,0,sizeof(online));
    online.offline=native.offline;online.fixed=fixed;
    online.balanced=native_balanced();online.jack=sony_jack_kind(online.balanced);
    if(!online.jack){native_decoder_failure("请插入耳机");return true;}
    online.index=(unsigned)native.index;online.revision=native.queue_revision;
    online.duration=(unsigned)duration;
    strcpy(online.id,id);strcpy(online.path,native.stream_path);
    if(!fixed)native_line(native.stream.out,online.announcement,sizeof(online.announcement));
    online.began=now();
    memset(&online_diagnostic,0,sizeof(online_diagnostic));
    online_diagnostic.began=online.began;online_diagnostic.observed_at=online.began;
    native.announced=true;
    return true; /* The key loop releases its grab on this tick. */
}
static bool online_launch(uint64_t t){
    struct sony_feed feed;
    if(online.fixed){
        int fd=online_final_fd();
        if(fd<0){online_diagnostic.reason=SD_ONLINE_SOURCE;return false;}
        bool opened=sony_feed_fixed(&feed,fd,native.total);
        close(fd);
        if(!opened){online_diagnostic.reason=SD_ONLINE_SOURCE;return false;}
    }else if(!sony_feed_open(&feed,online.path,native.total)){
        online_diagnostic.reason=SD_ONLINE_SOURCE;return false;
    }
    struct stat file;
    unsigned char magic[4];
    unsigned codec=sony_feed_header(&feed,0,magic,4)&&!memcmp(magic,"fLaC",4)?ZX_SONY_FLAC:ZX_SONY_MP3;
    uint32_t start=sp_audio_start(&feed,codec);
    uint32_t duration=start==UINT32_MAX?0:sp_track_duration(&feed,codec,online.duration);
    bool ok=duration&&!fstat(feed.fd,&file)&&file.st_ino;
    if(!ok){online_diagnostic.reason=SD_ONLINE_HEADER;sony_feed_close(&feed);return false;}
    online.duration=duration;
    if(!++native.sony_sequence)native.sony_sequence++;
    struct sc_control *c=&online.control;
    struct sp_source s={online.id,online.path,online.announcement,native.stream.pid,
      {native.sony_sequence,t,online.began,file.st_ino,0,0,0,0,
       online.balanced?44u:35u,codec,native.total,start}};
    c->current.view=(struct sp_selection){.wired=s.grant.output,.storage_local=true,.released=true};
    if(online.fixed){
        s.path=NULL;s.announcement=NULL;
        ok=sp_catalog_file(&c->pipe,SC_READER,&s,&c->current.view,t,feed.fd);
    }else ok=sp_catalog(&c->pipe,SC_READER,&s,&c->current.view,t);
    sony_feed_close(&feed);
    if(!ok){online_diagnostic.reason=SD_ONLINE_START_FAILED;return false;}
    c->pipe.attribute=online_reader;
    c->current.source=s;
    c->current.source.grant.duration_ms=online.duration;
    return true;
}
static bool online_cancel(void){
    if(!online_busy())return false;
    online.step=0;
    if(!online_diagnostic.reason)online_diagnostic.reason=SD_ONLINE_CANCEL;
    online.stopping=true;
    if(online.control.pipe.active)sc_drain(&online.control,now());
    return true;
}
/* Only a witnessed online selection may hand a paused or finished item
 * back to the queue. No playlist, path or row number is accepted here. */
static bool online_request_step(const char *body,size_t size){
    if(online.step||online.quarantine||!online_current()||!online_released()||
       (catalog.file.count&&!online.offline)||native_forgetting_phone())return false;
    uint64_t at=now();
    unsigned step=sc_clock_request(&online.clock,&online.control.slot,at,body,size,true,true);
    if(!step)return false;
    if(step==SC_END){
        if(!online_final_match())return false;
    }else if(order_target(catalog.file.count?catalog.base+native.index:native.index,
             catalog.file.count?(int)catalog.file.count:cJSON_GetArraySize(native.queue),
             step==SC_NEXT?1:-1)<0)return false;
    online.stopping=true;online.step=step;online.step_at=at;
    sc_drain(&online.control,at);
    return true;
}
static void online_end(bool failed){
    if(failed)online.quarantine=true;
    online_diagnostic_capture(0,true);
    if(online.quarantine){
        online.step=0;
        native.waiting=false;native.decoder_error=true;
        snprintf(native.message,sizeof(native.message),"Sony 会话退出未核实，已停止新播放");
        return;
    }
    memset(&online,0,sizeof(online));
    native.waiting=false;native.decoder_error=true;
    snprintf(native.message,sizeof(native.message),"Sony 播放会话已结束");
}
static void online_tick(void){
    if(online.quarantine)return;
    struct sc_control *c=&online.control;
    uint64_t t=now();
    native_poll_download();
    int progress=native_stream_progress(native.stream_path,&native.received,&native.total);
    if(online.step){
        /* SP_CLEAN includes the reader's drained acknowledgement, normal
         * unmount, exit code, and indexer reap. Do not reacquire keys or
         * touch a producer until a second post-exit idle observation. */
        bool same=online_selection()&&progress>=0&&
             (online.step!=SC_END||(progress==1&&!native.stream.pid&&native.total==native.received))&&
             !native_forgetting_phone()&&(!catalog.file.count||online.offline)&&
             online.control.slot.ticket==native.sony_sequence;
        unsigned phase=zx_sony_transfer_phase(online.step_at,online.clean_at,t,same,online_released());
        if(!phase){
            online_cancel();
            if(online.clean_at){online_end(false);return;}
        }else if(phase==2){
            int direction=online.step==SC_NEXT?1:online.step==SC_PREVIOUS?-1:0;
            memset(&online,0,sizeof(online));
            native.waiting=false;native.ended=direction==0;native.decoder_error=false;
            if(native.ended)native.elapsed=(unsigned)nint(native_song(),"duration");
            native_step(direction);
            return;
        }else if(online.clean_at)return;
    }
    if(!online.stopping&&!c->pipe.active&&!c->terminal&&progress==1&&!native.stream.pid)
        online.fixed=true;
    if(!online.step&&(!online_current()||progress<0||t<online.began||
       (online.fixed&&(progress!=1||native.stream.pid))||
       (!online.fixed&&!native.stream.pid&&progress!=1)))online_cancel();
    if(!online.stopping&&c->pipe.active&&!c->pipe.finalized&&progress==1&&!native.stream.pid){
        if(online_final_match()){
            c->pipe.finalized=true;
            /* Keep the selection and its clock. Only fresh file samples
             * can now prove current output, even during navigation. */
            online.clock.proven=online.clock.shared_at=0;
        }
        else online_cancel();
    }
    if(!online.stopping&&c->pipe.finalized&&progress!=1)online_cancel();
    if(!c->pipe.active&&!c->terminal){
        if(online.stopping||t-online.began>2000){
            if(!online.stopping)online_diagnostic.reason=SD_ONLINE_IDLE_EXPIRED;
            online_end(false);return;
        }
        if(native.stream.pid&&(progress==1||native.received==native.total))return;
        if(!online_released()){online.idle=0;return;}
        if(!online.idle){online.idle=t;return;}
        if(t-online.idle<150)return;
        if(!online_launch(t))online_end(false);
        else online_diagnostic_capture(SP_WAIT,false);
        return;
    }
    if(!online.stopping&&!c->slot.consumed&&(!online_released()||
       (!c->pipe.finalized&&native.stream.pid!=c->current.source.producer_pid)))online_cancel();
    if(c->slot.consumed&&!online.granted){
        online.granted=t;online.deadline=t+online.duration+90000;
    }
    if(!online.stopping&&online.granted&&(t>online.deadline||
       (sc_clock_start_expired(&online.clock,online.granted,t)&&online_released())))online_cancel();
    for(int i=0;i<8;i++){
        struct zx_sony_event e;
        struct zx_sony_transport clock;
        uint64_t at=now();
        bool valid=!online.stopping&&sc_clock_observe(&online.clock,&c->slot,at,&clock);
        int r=sc_poll(c,SC_INDEXER,at,valid?&clock:NULL,&e);
        online_diagnostic_capture(r,false);
        sc_clock_event(&online.clock,&c->slot,now(),r,&e);
        if(r==SP_WAIT)break;
        if(r==SP_CLEAN&&online.step){
            if(!online_released()||!online_selection()){online_end(false);return;}
            online.clean_at=now();return;
        }
        if(r==SP_CLEAN||r==SP_FAILED){online_end(r==SP_FAILED);return;}
    }
    native_wake(native_should_wake());
}
#endif
