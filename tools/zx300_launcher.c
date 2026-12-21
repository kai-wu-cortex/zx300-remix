/* SPDX-License-Identifier: MIT
 * Sony UI and streaming launcher. Loopback-only, per-boot capability for a fixed Sony desktop action. Own icx_key only while the cloud UI is active.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <arpa/inet.h>
#include <dirent.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "zx300_launcher_keys.h"
#include "zx300_model.h"
/* Lab probes only. Sony 2.02 has faulted inside zram_slot_free_notify
 * during normal UI startup. Never start zram in production builds. */
#ifdef ZX300_LAB_ZRAM
#include "native-cloud/zram_boot.h"
#endif
#define BASE "/system/vendor/rockbox-zx300"
static volatile sig_atomic_t stopping, stop_sender;
static void stop(int sig,siginfo_t *info,void *context) { (void)context;stop_sender=info?info->si_pid:0;stopping=sig; }
static uint64_t now(void)
{
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}
static bool model_ok(void)
{
    return zx300_device_model() != 0;
}
static int keyboard(void)
{
    for (int i = 0; i < 32; i++) {
        char path[64], name[128] = {0};
        snprintf(path, sizeof(path), "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        if (ioctl(fd, EVIOCGNAME(sizeof(name)), name) >= 0 && !strcmp(name, "icx_key")) return fd;
        close(fd);
    }
    return -1;
}
static char cloud_prefix[80];
static int cloud_listener(void)
{
    unsigned char random[32];char token[65];
    int rng=open("/dev/urandom",O_RDONLY|O_CLOEXEC);
    if(rng<0)return -1;
    ssize_t n=read(rng,random,sizeof(random));close(rng);
    if(n!=sizeof(random))return -1;
    for(unsigned i=0;i<sizeof(random);i++)snprintf(token+2*i,3,"%02x",random[i]);
    int s=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);
    struct sockaddr_in a={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    socklen_t len=sizeof(a);
    if(s<0)return -1;
    /* Accommodate Qt's parallel cover loads and a control/status request. */
    if(bind(s,(struct sockaddr*)&a,sizeof(a))||listen(s,8)||getsockname(s,(struct sockaddr*)&a,&len)){close(s);return -1;}
    int f=open("/tmp/zx300-cloud-endpoint",O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW|O_CLOEXEC,0600);
    if(f<0){close(s);return -1;}
    dprintf(f,"%u %s\n",ntohs(a.sin_port),token);close(f);
    snprintf(cloud_prefix,sizeof(cloud_prefix),"/%s/",token);
    return s;
}
static pid_t sony_pid(void)
{
    DIR *d=opendir("/proc");if(!d)return 0;
    struct dirent *e;pid_t result=0;
    while((e=readdir(d))) {
        char *end;long p=strtol(e->d_name,&end,10);if(*end||p<=1)continue;
        char path[64],comm[64]={0};snprintf(path,sizeof(path),"/proc/%ld/comm",p);
        FILE *f=fopen(path,"r");if(!f)continue;
        if(fgets(comm,sizeof(comm),f)&&!strcmp(comm,"HgrmMediaPlayer\n"))result=p;
        fclose(f);if(result)break;
    }
    closedir(d);return result;
}
static bool audio_idle_checked(bool require_wired_ports)
{
    /* Native A2DP bypasses ALSA. A connected PCM socket means Sony is busy. */
    FILE *bt=fopen("/proc/net/unix","r");if(!bt)return false;
    char socket_line[512];bool bt_busy=false;
    while(fgets(socket_line,sizeof(socket_line),bt)){
        unsigned long ref,protocol,flags,type,state;char addr[40],inode[40],path[160];
        if(sscanf(socket_line,"%39s %lx %lx %lx %lx %lx %39s %159s",addr,&ref,&protocol,&flags,&type,&state,inode,path)==8 &&
           type==1&&state==3&&!strcmp(path,"@pst::services::bttransmitterservice"))bt_busy=true;
    }fclose(bt);if(bt_busy)return false;
    bool found=false;
    for(int i=0;i<8;i++) {
        char path[96],line[48];snprintf(path,sizeof(path),"/proc/asound/card0/pcm%dp/sub0/status",i);
        FILE *f=fopen(path,"r");if(!f){
            if(require_wired_ports&&i<6)return false;
            continue;
        }
        found=true;bool closed=fgets(line,sizeof(line),f)&&!strcmp(line,"closed\n");fclose(f);
        if(!closed)return false;
    }
    return found;
}
static bool audio_idle(void){return audio_idle_checked(false);}
#define ZX_ANALYZER
#ifdef ZX300_RUST_LITE
/* Reuse the existing UI identity check. Never enumerate /proc on an art request. */
static pid_t sony_ui_pid;
#define ZX_SONY_UI_PID sony_ui_pid
static bool sony_keys_released;
#define ZX_SONY_KEYS_RELEASED sony_keys_released
#include "sony_release_keys.h"
#endif
#include "native-cloud/analyzer_link.h"
#ifdef ZX_SONY_CATALOG_LAB
static bool online_busy(void);
static bool online_begin(int progress);
static void online_tick(void);
static bool online_cancel(void);
static bool online_grant_safe(void);
static bool online_cacheable(void);
static bool online_prefetch_position(unsigned *position,int *duration);
#endif
static bool cloud_owns_keys(bool active){
#ifdef ZX_SONY_CATALOG_LAB
    return active&&!online_busy();
#else
    return active;
#endif
}
#include "native-cloud/service.h"
#ifdef ZX_STOCK_DIRECT
#include <sound/asound.h>
#include "native-cloud/output_policy.h"
/* The saved routing preference survives unplugging. Only read the mixer,
 * before closing the player and again after release. Sony owns its volume. */
static int sony_jack_enum(int fd,const char *name){
    struct snd_ctl_elem_value v={0};
    v.id.iface=SNDRV_CTL_ELEM_IFACE_MIXER;
    snprintf((char *)v.id.name,sizeof(v.id.name),"%s",name);
    if(ioctl(fd,SNDRV_CTL_IOCTL_ELEM_READ,&v)<0)return -1;
    return (int)v.value.enumerated.item[0];
}
static int sony_jack_snapshot(bool *balanced){
    int fd=open("/dev/snd/controlC0",O_RDONLY|O_NONBLOCK|O_CLOEXEC);
    if(fd<0)return 0;
    int se=sony_jack_enum(fd,"jack status se"),btl=sony_jack_enum(fd,"jack status btl");
    close(fd);
    if(output_jack_ok(false,se,btl)){*balanced=false;return se;}
    if(output_jack_ok(true,se,btl)){*balanced=true;return btl;}
    return 0;
}
static int sony_jack_kind(bool balanced){
    bool actual=false;
    int kind=sony_jack_snapshot(&actual);
    return actual==balanced?kind:0;
}
#define ZX_ANALYZER_JACK 1
#endif
#ifdef ZX_SONY_CATALOG_LAB
#include "native-cloud/sony_online_lab.h"
#endif
#include "native-cloud/analyzer_service.h"
#define ZX_WAVE
#include "native-cloud/wave_stats.h"
#include "native-cloud/http.h"
#include "native-cloud/var_swap_config.h"
#if ZX300_VAR_SWAP
#ifndef ZX300_RUST_LITE
#error "File swap requires the Rust pressure policy"
#endif
#include <sys/prctl.h>
#include "native-cloud/var_swap.h"
/* Never provision storage or wait for disk I/O in the event loop. */
static void var_swap_tick(bool eligible) {
    static pid_t worker;
    static enum zxvs_task task;
    static struct zxvs_schedule schedule;
    if (worker>0) {
        int status;
        pid_t done=waitpid(worker,&status,WNOHANG);
        if (!done || (done<0 && errno==EINTR)) return;
        worker=0;
        int rc=done<0||!WIFEXITED(status)?ZXVS_UNCONFIRMED:-WEXITSTATUS(status);
        zxvs_completed(&schedule,task,rc);
        return;
    }
    if (schedule.settled||stopping) return;
    bool active=eligible&&native.active;
    bool idle=eligible&&!native.active&&!native.player&&!apple.id&&!batch.running&&
              !native.stream.pid&&!native.prefetch.pid&&!cache_saves[0].pid&&!cache_saves[1].pid;
    if(active)rust_pressure_sample();
    task=zxvs_next(&schedule,now(),idle,active,active&&rust_take_swap_request());
    if(task==ZXVS_WAIT)return;
    pid_t owner=getpid();
    worker=fork();
    if(worker<0){worker=0;return;}
    if(!worker){
        if(prctl(PR_SET_PDEATHSIG,SIGKILL)||getppid()!=owner)_exit(1);
        alarm(90);
        /* Drop every inherited descriptor except stderr, including the
         * keyboard grab, playback pipes and local listener. */
        DIR *table=opendir("/proc/self/fd");
        if(!table)_exit(1);
        struct dirent *entry;
        while((entry=readdir(table))){
            if(entry->d_name[0]=='.')continue;
            int n=atoi(entry->d_name);
            if(n!=dirfd(table)&&n!=STDERR_FILENO)close(n);
        }
        closedir(table);
        if(stopping||getppid()!=owner)_exit(1);
        if(task==ZXVS_PREPARE){
            /* Even an incomplete directory belongs to a previous attempt.
             * Activation always checks the entire file independently. */
            if(!zxvs_missing(AT_FDCWD,ZXVS_ROOT "/" ZXVS_DIR))_exit(-ZXVS_INCOMPLETE);
            if(!audio_idle_checked(true))_exit(-ZXVS_DENIED);
        }
        int rc=task==ZXVS_PREPARE?zx_var_swap_prepare():zx_var_swap_activate();
        fprintf(stderr,"VAR_SWAP %s=%d\n",task==ZXVS_PREPARE?"prepare":"activation",rc);
        _exit(rc<0?-rc:0);
    }
}
#endif

static void keyboard_lost(int *fd,struct launcher_keys *keys)
{
    /* The grab belongs to the open file description, never the fd number.
     * Give up playback before accepting another input source or session. */
    if(native.active||native.player)native_close();
    launcher_keys_reset(keys,*fd);
#ifdef ZX_SONY_RELEASE_KEYS_H
    sr_keys_bind(-1,NULL);
#endif
    if(*fd>=0)close(*fd);
    *fd=-1;
}

int main(void)
{
    if (geteuid() != 0 || !model_ok()) return 2;
    int lock = open("/tmp/zx300-launcher.lock", O_CREAT | O_RDWR, 0600);
    if (lock < 0 || flock(lock, LOCK_EX | LOCK_NB)) return 0;
    /* Retain the lock in the daemon, not in shell children. */
    fcntl(lock, F_SETFD, FD_CLOEXEC);
    signal(SIGHUP,SIG_IGN); /* Survive the ADB/boot parent closing during daemon startup. */
    if (daemon(0, 0)) return 2;
    FILE *pidfile = fopen("/tmp/zx300-launcher.pid", "w");
    if (!pidfile) return 2;
    fprintf(pidfile, "%d\n", getpid()); fclose(pidfile);
    int log = open("/data/rockbox-zx300/launcher.log", O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (log >= 0) { dup2(log, 1); dup2(log, 2); if (log > 2) close(log); }
    setvbuf(stdout, NULL, _IOLBF, 0);
    struct sigaction sa={0};sa.sa_sigaction=stop;sa.sa_flags=SA_SIGINFO;sigemptyset(&sa.sa_mask);sigaction(SIGTERM,&sa,NULL);sigaction(SIGINT,&sa,NULL);
    signal(SIGPIPE, SIG_IGN); umask(077);
#ifdef ZX300_LAB_ZRAM
    /* Run independently of Sony injection, before opening any sockets. */
    pid_t swap_child=fork();
    if(swap_child==0){
        /* Retain the instance lock for this bounded worker, never across exec. */
        zram_wait_nodes();
        fprintf(stderr,"ZRAM_BOOT %s\n",zram_boot());
        _exit(0);
    }
    if(swap_child<0)perror("zram worker");
#else
    fprintf(stderr,"ZRAM_BOOT disabled-by-build\n");
#endif
#if ZX300_VAR_SWAP
    fprintf(stderr,"VAR_SWAP policy=pressure size=16MiB\n");
#endif
    mkdir(NROOT,0700); chmod(NROOT,0700);
    native_load_volume();
    int listener=cloud_listener();
    pid_t injected=0,inject_child=0,inject_target=0;uint64_t inject_after=now();
    int fd = -1; struct launcher_keys keys={0};
    puts("ZX300 launcher ready");
    while (!stopping) {
#ifdef ZX300_LAB_ZRAM
        if(swap_child>0){
            pid_t p=waitpid(swap_child,NULL,WNOHANG);
            if(p==swap_child || (p<0 && errno==ECHILD))swap_child=0;
        }
#endif
        if(inject_child) {
            int status;pid_t p=waitpid(inject_child,&status,WNOHANG);
            if(p==inject_child){if(WIFEXITED(status)&&!WEXITSTATUS(status))injected=inject_target;inject_child=0;}
        }
        if(listener>=0 && !inject_child && !native.active && !native.player && now()>=inject_after && access("/tmp/zx300-launch-session",F_OK)!=0) {
            pid_t sony=sony_pid();inject_after=now()+10000;
#ifdef ZX300_RUST_LITE
            sony_ui_pid=sony;
#endif
            if(sony && sony!=injected) {
                inject_target=sony;inject_child=fork();
                if(!inject_child){execl("/system/xbin/busybox","busybox","sh",BASE "/sony-cloud-entry.sh",NULL);_exit(127);}
                if(inject_child<0)inject_child=0;
            }
        }
        native_prefetch_tick();native_tick();
#if ZX300_VAR_SWAP
        var_swap_tick(!inject_child);
#endif
        az_drain();wave_tick();apple_tick();
        /* Do not allow /open to race an existing UI reload. */
#ifdef ZX_SONY_KEYS_RELEASED
        sony_keys_released=fd>=0&&!keys.grabbed&&!keys.passing_power;
#endif
        if(listener>=0)cloud_accept(listener,inject_child||fd<0);
        if(!native.active)keys.passing_power=false;
        bool take_keys=cloud_owns_keys(native.active);
        if(fd>=0 && keys.grabbed!=(take_keys&&!keys.passing_power)) {
            if(!launcher_keys_grab(&keys,fd,take_keys,&native.hold,native.key_down)){
                keyboard_lost(&fd,&keys);
                continue;
            }
            /* Close the gap between /open's first idle check and the grab.
             * An already playing decoder may own PCM during power handoff. */
            if(take_keys&&!native.player&&!audio_idle()){native_close();continue;}
        }
        if (fd < 0) {
            fd = keyboard();
            if (fd < 0) { sleep(1); continue; }
            if(!launcher_keys_sync(&keys,fd,&native.hold,native.key_down)){
                keyboard_lost(&fd,&keys);
                continue;
            }
#ifdef ZX_SONY_RELEASE_KEYS_H
            sr_keys_bind(fd,&keys);
#endif
        }
        /* Local cover requests arrive in bursts. Wake on the next pending
         * request instead of charging 50 ms per image. Still accept only one
         * per pass, so playback, input and the analyzer keep their turn. */
        struct pollfd wake[2]={{fd,POLLIN,0},{listener,POLLIN,0}};
        if (poll(wake, (native.active || apple.id || az_until>now())?2:1, 50) < 0 && errno != EINTR) {perror("keyboard poll");break;}
        struct pollfd p=wake[0];
        if (p.revents & (POLLERR | POLLHUP | POLLNVAL)) {keyboard_lost(&fd,&keys);continue;}
        struct input_event e;
        int rc;
        while ((rc=launcher_key_read(fd,&e))>0) {
            enum launcher_key_action action=launcher_key_route(&keys,cloud_owns_keys(native.active),&e);
            if(action==ZX_KEY_RESYNC){
                if(!launcher_keys_sync(&keys,fd,&native.hold,native.key_down))rc=-1;
                break;
            }
            if(action==ZX_KEY_HANDOFF){
                /* ZX300 uses a separate Sony power device. Preserve the
                 * older shared-key handoff, with no duplicate media keys. */
                if(ioctl(fd,EVIOCGRAB,0)<0){rc=-1;break;}
                keys.grabbed=false;keys.passing_power=true;
                int output=-1;
                char link[64],path[128];snprintf(link,sizeof(link),"/proc/self/fd/%d",fd);
                ssize_t length=readlink(link,path,sizeof(path)-1);
                if(length>0){path[length]=0;output=open(path,O_WRONLY|O_CLOEXEC);
                    if(output>=0){struct input_event ev[2];memset(ev,0,sizeof(ev));ev[0]=e;ev[1].type=EV_SYN;ssize_t sent=write(output,ev,sizeof(ev));(void)sent;close(output);}}
                continue;
            }
            if(action==ZX_KEY_CLOUD)native_key(e.code,e.value);
        }
        if(rc<0){keyboard_lost(&fd,&keys);continue;}
    }
    printf("launcher exit signal=%d sender=%d\n",(int)stopping,(int)stop_sender);
    apple_clear();native_close();for(int i=0;i<2;i++)native_cancel(&cache_saves[i].pid); cJSON_Delete(native.queue);
    launcher_keys_reset(&keys,fd);
    if (fd >= 0) close(fd);
    if(listener>=0)close(listener);
    unlink("/tmp/zx300-cloud-endpoint");
    unlink("/tmp/zx300-launcher.pid");
    return 0;
}
