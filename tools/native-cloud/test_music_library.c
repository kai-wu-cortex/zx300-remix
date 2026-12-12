/* SPDX-License-Identifier: MIT. Run from a fresh temporary directory. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#define main previous_service_main
#define NROOT "./session"
#define NCACHE "./session/cloud"
#define NETEASE_MUSIC_ROOT "./MUSIC"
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
 j=cache_catalog(0);assert(nint(j,"total")==3);cJSON_Delete(j);
 cJSON *invalid=cJSON_Parse("[\"123\",\"../456\"]");assert(!cache_delete_selected(invalid,0,"",""));cJSON_Delete(invalid);
 invalid=cJSON_Parse("[\"123\",\"123\"]");assert(!cache_delete_selected(invalid,0,"",""));cJSON_Delete(invalid);
 cJSON *ids=cJSON_Parse("[\"123\",\"456\",\"789\"]");
 j=cache_delete_selected(ids,20,"123","456");assert(j&&nint(j,"protected")==2&&nint(j,"removed")==1&&nint(j,"offset")==0);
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
 puts("Music library persistence, collisions, offline lookup and scoped cleanup passed");
 return 0;
}
