"""Run real queue-selection and metadata-reaping code with injected I/O.

The only extracted sections are the public play action, native_play_target,
and native_tick's child-reaping prefix. No copy of their admission/ownership
conditions is maintained in the test harness.
"""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tools/native-cloud"


class MetadataOwner(unittest.TestCase):
    def test_queue_replacement_early_return_and_late_metadata(self):
        service = (SRC / "service.h").read_text(encoding="utf-8")
        playback = (SRC / "playback_service.h").read_text(encoding="utf-8")
        catalog = (SRC / "cache_catalog.h").read_text(encoding="utf-8")
        selection = ""
        if "static inline void native_selection_changed(" in playback:
            selection = "static inline void native_selection_changed(" + playback.split(
                "static inline void native_selection_changed(", 1)[1].split(
                '\n#ifdef NETEASE_KEEP_SONGS\n#include "cache_catalog.h"', 1)[0]
        window = "static bool catalog_window(" + catalog.split(
            "static bool catalog_window(", 1)[1].split("\n/* For internal shuffle only.", 1)[0]
        target = playback.split("static void native_play_target(", 1)[1].split(
            "\n#ifdef NETEASE_KEEP_SONGS\n#include \"cache_batch.h\"", 1)[0]
        target = "static void native_play_target(" + target
        action = service.split(' if(!strcmp(cmd,"play")){', 1)[1].split(
            '\n if(!strcmp(cmd,"daily")){', 1)[0]
        action = ' if(!strcmp(cmd,"play")){' + action
        tick = playback.split("static void native_tick(void){", 1)[1]
        reap = tick[tick.index(" for(int i=0;i<5;i++){"):tick.index("  native.revision++;")]
        prefix = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "cJSON.h"
#define NETEASE_KEEP_SONGS 1
#define ZX300_RUST_LITE 1
#define MEDIA_ART 1
#define MEDIA_PLAY 1
#define CATALOG_RADIUS 3
#define SIGTERM 15
#define WIFEXITED(s) ((s)==0)
#define WEXITSTATUS(s) (s)
typedef int pid_t;
struct native_job { pid_t pid; char arg[20],kind[32],out[128]; };
static struct {
 cJSON *queue; int index,player; unsigned queue_revision;
 bool output_resume,offline,offline_only,waiting,active,clearing,ended,liked,art_ready,stream_failed;
 bool prefetch_failed; unsigned elapsed,received,total,source_rate,source_bits,source_channels,output_bits;
 unsigned prefetch_received,prefetch_total,prefetch_retries,art_attempts,art_revision,lyric_revision;
 uint64_t art_retry_at,art_last_attempt,prefetch_retry_at;
 char prefetch_path[512],prefetch_id[20],stream_path[512],message[256],lrc[128];
 struct native_job jobs[5],prefetch,stream;
} native;
struct catalog_header { unsigned count; };
static struct { int base; struct catalog_header file; } catalog;
static cJSON *window_rows;
static bool power_ready,pan_audio;
static unsigned cancels,starts,reaped,signals;
static char first_stopped[20];
int kill(pid_t pid,int signal){assert(pid>1&&signal==SIGTERM);signals++;return 0;}
static const char *nstr(const cJSON*j,const char*k){cJSON*v=cJSON_GetObjectItemCaseSensitive(j,k);return cJSON_IsString(v)?v->valuestring:"";}
static int nint(cJSON*j,const char*k){cJSON*v=cJSON_GetObjectItemCaseSensitive(j,k);return cJSON_IsNumber(v)?v->valueint:0;}
static cJSON *native_song(void){return cJSON_GetArrayItem(native.queue,native.index);}
static bool native_id(const char *id){return *id&&strlen(id)<=18&&strspn(id,"0123456789")==strlen(id);}
static bool cache_id(const char *id){return native_id(id);}
static cJSON *catalog_rows(FILE*f,const struct catalog_header*h,int start,unsigned count){
 (void)f;(void)h;(void)start;(void)count;return cJSON_Duplicate(window_rows,true);
}
static bool native_forgetting_phone(void){return false;}
static bool decoder_power_retry(void){return power_ready;}
static bool native_bluetooth(void){return false;}
static bool native_pan_owned(void){return true;}
static bool native_pan_audio(void){return pan_audio;}
static void native_line(const char *path,char*out,size_t size){snprintf(out,size,"%s",strstr(path,"audio-status")?"connecting":"liked");}
static void native_read(const char *path,char*out,size_t size){(void)path;snprintf(out,size,"old track lyric");}
static bool catalog_jump(int index){(void)index;return false;}
static bool catalog_bind(const char *ticket,int index,const char *id){(void)ticket;(void)index;(void)id;return false;}
static void catalog_detach(void){}
static void catalog_slide(void){}
static void order_reset(void){}
static int native_stream_progress(const char*path,unsigned*received,unsigned*total){(void)path;*received=*total=0;return 0;}
static void native_cancel(pid_t *pid){if(*pid)cancels++;*pid=0;}
static void native_companion_reset(void){}
static void native_companion_begin(const char *id){assert(!strcmp(id,nstr(native_song(),"id")));}
static void native_stop_audio(void){if(!*first_stopped)snprintf(first_stopped,sizeof(first_stopped),"%s",nstr(native_song(),"id"));native.player=0;}
static void native_drop_prefetch(void){native.prefetch_id[0]=0;native.prefetch.pid=0;}
static const char *native_quality(void){return "lossless";}
static bool cache_matches(const char *id,const char *quality){(void)id;(void)quality;return false;}
static bool cache_ready(const char *id,char *path,size_t size){(void)id;(void)path;(void)size;return false;}
static bool native_start_stream(struct native_job *job,char *path,size_t size,const char *id,const char *slot){
 (void)path;(void)size;(void)id;(void)slot;starts++;job->pid=200;return true;
}
static bool media_cover(const char *id){(void)id;return false;}
static bool media_lyrics(const char *id,char *out,size_t size){(void)id;(void)out;(void)size;return false;}
static void media_offer(const char *id,unsigned owner){(void)id;(void)owner;}
static void media_notify(const char *id,unsigned part){(void)id;(void)part;}
static uint64_t native_art_retry_at(bool failed){(void)failed;return 0;}
static pid_t native_poll_child(pid_t pid,int *status){assert(pid>0);*status=0;reaped++;return pid;}
'''
        main = r'''
static void fresh(void){
 cJSON_Delete(native.queue);memset(&native,0,sizeof(native));
 native.queue=cJSON_CreateArray();assert(native.queue);
 for(int i=0;i<20;i++)assert(cJSON_AddItemToArray(native.queue,cJSON_Parse("{\"id\":\"123\",\"name\":\"old\",\"duration\":200000}")));
 native.index=19;native.active=true;power_ready=true;pan_audio=false;cancels=starts=reaped=signals=0;
 first_stopped[0]=0;
 native.art_ready=native.liked=true;native.art_revision=5;native.lyric_revision=7;
 native.elapsed=90000;native.source_rate=96000;native.source_bits=24;native.source_channels=2;native.output_bits=24;
 strcpy(native.lrc,"keep current");
 for(int i=1;i<=4;i++){native.jobs[i].pid=100+i;strcpy(native.jobs[i].arg,"123");strcpy(native.jobs[i].out,"metadata.out");}
}
int main(void){
 /* The real play action replaces the queue before the real target function
  * hits either of its early returns. The two old jobs really remain alive. */
 for(int gate=0;gate<2;gate++)for(int choice=0;choice<3;choice++){
  fresh();power_ready=gate!=0;pan_audio=gate!=0;
  cJSON *req=cJSON_Parse(choice==2?
   "{\"command\":\"play\",\"queue\":[{\"id\":\"123\"}],\"index\":0}":choice?
   "{\"command\":\"play\",\"queue\":[{\"id\":\"456\"},{\"id\":\"789\"}],\"index\":1}":
   "{\"command\":\"play\",\"queue\":[{\"id\":\"456\",\"name\":\"new\",\"duration\":200000}],\"index\":0}");
  assert(req&&apply_play(req));cJSON_Delete(req);
  assert(!strcmp(first_stopped,"123"));
  assert(!strcmp(nstr(native_song(),"id"),choice==2?"123":choice?"789":"456")&&native.index==(choice==1)&&native.queue_revision==1);
  assert(!cancels&&!starts&&native.jobs[2].pid&&native.jobs[3].pid);
  assert(signals==4); /* Asynchronous cancellation keeps PID ownership. */
  for(int i=1;i<5;i++)assert(!*native.jobs[i].arg);
  assert(!*native.lrc&&!native.liked&&!native.art_ready&&native.art_revision==6&&native.lyric_revision==8);
  assert(!native.elapsed&&!native.source_rate&&!native.source_bits&&!native.source_channels&&!native.output_bits);
  if(gate)assert(strstr(native.message,"audio")!=NULL||*native.message);
  reap_metadata();assert(reaped==4&&!native.jobs[2].pid&&!native.jobs[3].pid);
  assert(!*native.lrc&&!native.liked&&!native.art_ready&&native.lyric_revision==8);
 }
 /* Same selection still receives successful metadata. Inactive or clearing
  * sessions must never receive a late completion, even when the ID matches. */
 for(int mode=0;mode<3;mode++){
  fresh();native.liked=false;native.active=mode!=1;native.clearing=mode==2;reap_metadata();
  if(!mode)assert(!strcmp(native.lrc,"old track lyric")&&native.liked&&native.lyric_revision==8);
  else assert(!strcmp(native.lrc,"keep current")&&!native.liked&&native.lyric_revision==7);
 }
 /* The successful selection path retains its existing cancellation. */
 fresh();cJSON *req=cJSON_Parse("{\"command\":\"play\",\"queue\":[{\"id\":\"456\",\"duration\":200000}],\"index\":0}");
 assert(apply_play(req));cJSON_Delete(req);assert(cancels==4&&starts==1);
 reap_metadata();assert(!reaped&&!*native.lrc&&!native.liked);
 /* Real cached queue commits clear on restart. A normal same-song catalog
  * relocation must preserve metadata and leave existing children alone. */
 for(int restart=0;restart<2;restart++){
  fresh();window_rows=cJSON_Parse(restart?"[{\"id\":\"456\"}]":"[{\"id\":\"123\"}]");
  struct catalog_header header={.count=1};
  assert(catalog_window(NULL,&header,0,restart?"456":"123",restart!=0));
  assert(native.index==0);
  if(restart){assert(!strcmp(first_stopped,"123")&&signals==4&&!*native.lrc&&!native.art_ready&&!native.liked);reap_metadata();assert(!*native.lrc&&!native.liked);}
  else assert(!*first_stopped&&!signals&&!strcmp(native.lrc,"keep current")&&native.art_ready&&native.liked&&native.lyric_revision==7);
  cJSON_Delete(window_rows);window_rows=NULL;
 }
 cJSON_Delete(native.queue);puts("real queue early-return and stale metadata ownership passed");return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            source = path / "metadata_owner.c"
            source.write_text(prefix + selection + window + target + "\nstatic void native_play(int i){native_play_target(i,false);}\n"
                              + 'static bool apply_play(cJSON*j){const char *cmd=nstr(j,"command"),*arg=nstr(j,"arg");\n'
                              + action + "\nreturn false;}\nstatic void reap_metadata(void){\n"
                              + reap + "\n}}\n" + main, encoding="utf-8")
            deps = Path(os.environ.get("CJSON_DIR", ROOT / "build/audio-test-deps"))
            exe = path / ("metadata_owner.exe" if os.name == "nt" else "metadata_owner")
            cmd = shlex.split(os.environ.get("CC", "cc"))
            cmd += ["-std=c11", "-Wall", "-Wextra", "-Werror", "-O1", "-UNDEBUG",
                    "-I"+str(deps), str(source), str(deps/"cJSON.c"), "-o", str(exe)]
            built = subprocess.run(cmd, timeout=120, capture_output=True)
            self.assertEqual(built.returncode, 0, built.stderr.decode(errors="replace"))
            ran = subprocess.run([str(exe)], timeout=30, capture_output=True)
            self.assertEqual(ran.returncode, 0, ran.stderr.decode(errors="replace"))

    def test_catalog_real_files_keep_sliding_same_selection(self):
        # This existing integration suite creates thousands of records. Keep
        # its real filesystem work isolated from the checkout and device.
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            deps = Path(os.environ.get("CJSON_DIR", ROOT / "build/audio-test-deps"))
            exe = path / ("catalog.exe" if os.name == "nt" else "catalog")
            cmd = shlex.split(os.environ.get("CC", "cc"))
            cmd += ["-std=c11", "-Wall", "-Wextra", "-Werror", "-O1", "-UNDEBUG",
                    "-I"+str(deps), str(SRC/"test_cache_catalog.c"), str(deps/"cJSON.c"),
                    "-o", str(exe)]
            built = subprocess.run(cmd, timeout=120, capture_output=True)
            self.assertEqual(built.returncode, 0, built.stderr.decode(errors="replace"))
            ran = subprocess.run([str(exe)], cwd=path, timeout=90, capture_output=True)
            self.assertEqual(ran.returncode, 0, ran.stderr.decode(errors="replace"))


if __name__ == "__main__":
    unittest.main()
