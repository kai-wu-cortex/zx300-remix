/* SPDX-License-Identifier: MIT. Run from a fresh temporary directory. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main previous_service_main
#define NROOT "./session"
#ifndef ZX300_RUST_LITE
#define CLOUD_DSP_DIR NROOT
#endif
#define NETEASE_CARD "./unmounted"
#define NCACHE "./session/cloud"
#define NETEASE_MUSIC_ROOT "./MUSIC"
#define AUDIO_HOLD "./session/test-sony-audio"
#define PAN_AUDIO_MODE "./session/test-pan-audio"
#define CLOUD_QUALITY_FILE "./session/test-quality"
#include "test_service.c"
#undef main

static void fixture(const char *path,const char *data){
 int f=open(path,O_WRONLY|O_CREAT|O_EXCL,0600);assert(f>=0);
 assert(write(f,data,strlen(data))==(ssize_t)strlen(data));assert(!close(f));
}
static void verify_song(const char *id,const char *expected){
 char path[512],bytes[32]={0};assert(cache_ready(id,path,sizeof(path)));
 int f=library_open(path);struct stat st;assert(f>=0&&!fstat(f,&st));
 size_t n=strlen(expected);assert(n<sizeof(bytes)&&st.st_size>=(off_t)n);
 if(strcmp(id,"789"))assert(library_marked(f,id)&&!library_marked(f,"111"));
 assert(pread(f,bytes,n,st.st_size-n)==(ssize_t)n&&!memcmp(bytes,expected,n));close(f);
 unsigned a,b;assert(native_stream_progress(path,&a,&b)==1&&a==b&&a==(unsigned)st.st_size);
}
static void check_cached_playback(void){
 /* Use the real asynchronous stream and prefetch publishers. Change tracks
  * before reaping either child, then play back entirely from disk. */
 native.queue=cJSON_Parse("[{\"id\":\"811\",\"name\":\"Now\"},{\"id\":\"812\",\"name\":\"Next\"}]");
 native.active=true;native.offline_only=true;
 for(int i=0;i<2;i++){
  char path[256],state[280];
  snprintf(path,sizeof(path),NCACHE "/stream-%d-13.mp3",811+i);
  snprintf(state,sizeof(state),"%s.state",path);
  fixture(path,"\xff\xfb\x90\x64test");fixture(state,"8 8 1\n");
  native_save_audio(path,cJSON_GetArrayItem(native.queue,i),i);
  assert(cache_saves[i].pid>0);
  native_remove_stream(path);
 }
 native.index=1;
 for(int i=0;i<500&&(cache_saves[0].pid||cache_saves[1].pid);i++){native_save_tick();usleep(10000);}
 assert(media.count==2&&media_waiting("811",MEDIA_ART)&&media_waiting("812",MEDIA_LRC));
 media_stop(MEDIA_PLAY);
 fixture(NCACHE "/811.jpg","\xff\xd8\xff\xd9");fixture(NCACHE "/811.lrc","[00:01]第一首");
 fixture(NCACHE "/812.jpg","\xff\xd8\xff\xd9");fixture(NCACHE "/812.lrc","[00:02]下一首");
 assert(!cache_clear_temporary());
 for(int i=1;i>=0;i--){
  native_play(i);
  assert(native.offline&&native.art_ready&&!media.count&&!native.stream.pid);
  assert(!strcmp(native.lrc,i?"[00:02]下一首":"[00:01]第一首"));
  for(int slot=0;slot<5;slot++)assert(!native.jobs[slot].pid);
 }
 native_close();cJSON_Delete(native.queue);native.queue=NULL;
 puts("Both save slots, immediate switch, persistence and offline playback with no workers passed");
}
static cJSON *scan_page(int kind,unsigned offset){
 char *data=NULL;
 int status=local_request(kind,offset,&data);
 assert(status==202);
 for(unsigned i=0;status==202&&i<1000;i++){
  usleep(5000);
  status=local_request(kind,offset,&data);
 }
 assert(status==200&&data&&!local_job.pid&&!local_job.kind);
 cJSON *j=cJSON_Parse(data);free(data);assert(j);return j;
}
static void check_local_browser(void){
 assert(!mkdir(NETEASE_CARD,0700)); /* Same volume: not a mounted SD card. */
 assert(library_folder_open("sd:",true)<0);
 assert(access(NETEASE_CARD "/MUSIC",F_OK));
 assert(!library_folder_valid("i:/absolute")&&!library_folder_valid("i:Dir/../Other"));
 assert(!library_folder_valid("i:Dir//sub")&&!library_folder_valid("sd:Dir/"));
 assert(!library_folder_valid("i:foo\nRX2")&&!library_folder_valid("i:Dir\\Other"));
 assert(!mkdir(NETEASE_MUSIC_ROOT "/Local",0700));
 assert(!symlink("Local",NETEASE_MUSIC_ROOT "/Linked"));
 assert(library_folder_open("i:Linked",false)<0);
 assert(!symlink("../../song",NETEASE_MUSIC_ROOT "/Local/linked.mp3"));
 assert(!library_local_path_valid(NETEASE_MUSIC_ROOT "/Local/linked.mp3"));
 assert(!library_local_path_valid(NETEASE_MUSIC_ROOT "/../song.mp3"));
 assert(!library_local_path_valid(NETEASE_MUSIC_ROOT "//Local/linked.mp3"));
 native.active=true;
 cJSON *cmd=cJSON_Parse("{\"command\":\"download-folder\",\"arg\":\"i:Local\"}");
 assert(native_action(cmd));cJSON_Delete(cmd);
 *download_folder=0;cloud_load_player_options();
 assert(!cache_to_card&&!strcmp(library_download_current(),"i:Local"));
 int f=open("song",O_RDONLY);
 cJSON *song=cJSON_Parse("{\"id\":\"901\",\"name\":\"Local Song\",\"artist\":\"Example\"}");
 assert(f>=0&&cache_commit(f,song,8));close(f);cJSON_Delete(song);
 char record[576];
 native_read(OFFLINE "/901.mp3.state",record,sizeof(record));
 assert(strstr(record,"\nRX3\ni:Local\n")&&!access(NETEASE_MUSIC_ROOT "/Local/Example - Local Song.mp3",F_OK));
 cmd=cJSON_Parse("{\"command\":\"cache-location\",\"arg\":\"internal\"}");
 assert(native_action(cmd));cJSON_Delete(cmd);cloud_load_player_options();
 assert(!strcmp(library_download_current(),"i:NetEase"));
 verify_song("901","test");
 char *key=strstr(record,"i:Local");assert(key);
 strcpy(key,"Local\n");assert(cache_write(OFFLINE "/901.mp3.state",record));verify_song("901","test");
 strcpy(key,"../Local\n");assert(cache_write(OFFLINE "/901.mp3.state",record));assert(!cache_metadata("901"));
 strcpy(key,"i:Linked\n");assert(cache_write(OFFLINE "/901.mp3.state",record));assert(!cache_metadata("901"));
 strcpy(key,"i:Local\n");assert(cache_write(OFFLINE "/901.mp3.state",record));verify_song("901","test");
 for(int i=0;i<40;i++){
  char name[120];snprintf(name,sizeof(name),NETEASE_MUSIC_ROOT "/Local/%u.MP3",i);
  fixture(name,"\xff\xfb\x90\x64test");
 }
 cmd=cJSON_Parse("{\"command\":\"local-folder\",\"arg\":\"i:Local\"}");
 assert(native_action(cmd));cJSON_Delete(cmd);
 strcpy(local_folder,"i:");cloud_load_player_options();assert(!strcmp(local_folder,"i:Local"));
 cJSON *folders=scan_page(LOCAL_FOLDERS,0);
 assert(cJSON_GetArraySize(cJSON_GetObjectItem(folders,"folders"))==3);cJSON_Delete(folders);
 for(unsigned page=0;page<3;page++){
  cJSON *j=scan_page(LOCAL_TRACKS,page*20);
  cJSON *rows=cJSON_GetObjectItem(j,"items");
  assert(cJSON_GetArraySize(rows)==(page==2?1:20));
  assert(cJSON_IsTrue(cJSON_GetObjectItem(j,"more"))==(page!=2));
  const cJSON *row=cJSON_GetArrayItem(rows,0);
  const char *id=nstr(row,"id"),*path=nstr(row,"localPath");
  assert(local_track_valid(id,path)&&!local_track_valid("123",path));
  assert(!library_local_path_valid(NETEASE_MUSIC_ROOT "/Linked/Example - Local Song.mp3"));
  cJSON *info=local_source_info(path);
  assert(info&&nint(info,"sr")==44100&&!strcmp(nstr(info,"format"),"mp3"));cJSON_Delete(info);
  if(page==2){
   cmd=cJSON_Parse("{\"command\":\"play\",\"index\":0,\"offline\":true}");
   cJSON_AddItemToObject(cmd,"queue",cJSON_Duplicate(rows,true));
   assert(native_action(cmd)&&native.offline&&native.waiting&&!native.stream.pid);
   assert(!strcmp(native.stream_path,path)&&!batch_start_current(id));
   native_prefetch_tick();assert(!native.prefetch.pid&&!native.jobs[1].pid);
   cJSON_Delete(cmd);native_close();cJSON_Delete(native.queue);native.queue=NULL;
  }
  cJSON_Delete(j);
 }
}
int main(void){
 assert(!mkdir(NROOT,0700));assert(!mkdir(NCACHE,0700));assert(cache_directory());
 unsigned char flac[47]="fLaC\200\0\0\42";
 memcpy(flac+42,"-test",5);
 int f=open("source",O_RDWR|O_CREAT|O_EXCL,0600);assert(f>=0&&write(f,flac,47)==47);
 cJSON *j=cJSON_Parse("{\"name\":\"a/b\",\"artist\":\"歌手\",\"id\":\"123\",\"quality\":{\"requested\":\"hires\"}}");
 assert(!cache_commit(f,j,4));assert(access(NETEASE_MUSIC_ROOT,F_OK));
 assert(!mkdir(NETEASE_MUSIC_ROOT,0700));assert(!mkdir(LIBRARY_DIR,0700));
 fixture(LIBRARY_DIR "/歌手 - a_b.flac","existing!");
 assert(cache_commit(f,j,47));assert(cache_commit(f,j,47));close(f);cJSON_Delete(j);
 assert(!access(LIBRARY_DIR "/歌手 - a_b (2).flac",F_OK));
 assert(access(OFFLINE "/123.mp3",F_OK));verify_song("123","-test");
 fixture("song","\xff\xfb\x90\x64test");f=open("song",O_RDONLY);
 j=cJSON_Parse("{\"name\":\"Track\",\"artist\":\"Artist\",\"id\":\"456\"}");
 assert(cache_commit(f,j,8));close(f);cJSON_Delete(j);verify_song("456","test");
 assert(!access(LIBRARY_DIR "/Artist - Track.mp3",F_OK));
 fixture(OFFLINE "/789.mp3","old");fixture(OFFLINE "/789.mp3.state","3 3 1\n");
 fixture(OFFLINE "/789.json","{\"id\":\"789\",\"bytes\":3}");verify_song("789","old");
 fixture(NCACHE "/stream-123-42.mp3","partial");fixture(OFFLINE "/456.part.42","partial");
 fixture(NCACHE "/account.json","private");fixture(LIBRARY_DIR "/mine.mp3","mine");
 assert(!cache_clear_temporary());assert(access(NCACHE "/stream-123-42.mp3",F_OK));
 assert(access(OFFLINE "/456.part.42",F_OK));assert(!access(NCACHE "/account.json",F_OK));
 assert(!access(LIBRARY_DIR "/mine.mp3",F_OK));verify_song("123","-test");
 verify_song("456","test");verify_song("789","old");
 j=catalog_build();assert(nint(j,"total")==3&&*nstr(j,"catalog"));cJSON_Delete(j);
 cJSON *invalid=cJSON_Parse("[\"123\",\"../456\"]");assert(!cache_delete_selected(invalid,0,"",""));cJSON_Delete(invalid);
 invalid=cJSON_Parse("[\"123\",\"123\"]");assert(!cache_delete_selected(invalid,0,"",""));cJSON_Delete(invalid);
 cJSON *ids=cJSON_Parse("[\"123\",\"456\",\"789\"]");
 j=cache_delete_selected(ids,20,"123","456");assert(j&&nint(j,"protected")==2&&nint(j,"removed")==1&&nint(j,"offset")==0);
 assert(cJSON_PrintPreallocated(j,native.result,sizeof(native.result),0));
 cache_prune_queue();
 cJSON *summary=cJSON_Parse(native.result);
 assert(summary&&!cJSON_GetObjectItem(summary,"deleted")&&nint(summary,"removed")==1&&
        nint(summary,"protected")==2&&!strcmp(nstr(summary,"catalog"),nstr(j,"catalog")));
 cJSON_Delete(summary);
 cJSON_Delete(j);assert(access(OFFLINE "/789.mp3",F_OK));verify_song("123","-test");verify_song("456","test");
 char saved[320];native_read(OFFLINE "/123.mp3.state",saved,sizeof(saved));
 assert(strstr(saved,"\n歌手 - a_b (2).flac\nRX2\n"));
 assert(cache_write(OFFLINE "/123.mp3.state","9 9 1\n歌手 - a_b.flac\nRX2\n"));
 assert(!cache_metadata("123"));
 assert(cache_write(OFFLINE "/123.mp3.state","9 9 1\n../source\n"));
 assert(!cache_metadata("123"));assert(library_open(OFFLINE "/123.mp3")<0);
 assert(!unlink(LIBRARY_DIR "/Artist - Track.mp3"));assert(!cache_metadata("456"));
 assert(!symlink("../../song",LIBRARY_DIR "/Artist - Track.mp3"));assert(!cache_metadata("456"));
 j=cache_delete_selected(ids,0,"","");assert(j&&nint(j,"failed")==3&&!nint(j,"removed"));cJSON_Delete(j);
 assert(!access("source",F_OK)&&!access("song",F_OK));
 assert(cache_write(OFFLINE "/123.mp3.state",saved));
 j=cache_delete_selected(ids,0,"","");assert(j&&nint(j,"removed")==1&&nint(j,"failed")==2);cJSON_Delete(j);cJSON_Delete(ids);
 assert(access(LIBRARY_DIR "/歌手 - a_b (2).flac",F_OK));
 assert(!access(LIBRARY_DIR "/歌手 - a_b.flac",F_OK));
 assert(!access(LIBRARY_DIR "/mine.mp3",F_OK)&&!access(NCACHE "/account.json",F_OK));
 check_cached_playback();
 check_local_browser();
 puts("Music library persistence, collisions, offline lookup and scoped cleanup passed");
 return 0;
}
