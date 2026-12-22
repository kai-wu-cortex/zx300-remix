"""Account protocol integration without a real account or external mutations."""
import subprocess,tempfile,unittest,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class AccountFlow(unittest.TestCase):
 def test_auth_pagination_and_logout(self):
  with tempfile.TemporaryDirectory() as td:
   code=r"""
#include <curl/curl.h>
#include "cJSON.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <stdbool.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <net/if.h>
#include <arpa/inet.h>
#include <poll.h>
#include <signal.h>
#include <time.h>
#define META_MAX (512*1024)
#define ALBUM_META ACCOUNT "/album-art"
struct sink {char *data;size_t size,max;};
static const char *err;
static int offline=0;
static int logged=1,song_calls,seen_like,qr_code=801,qr_requests;
static int daily_requests;
static int album_requests;
static const char *album_fixture;
static const char *daily_fixture,*request_post;
static int account_ready(void){return 1;}
static const char *str(const cJSON *j,const char *key){cJSON *v=cJSON_GetObjectItemCaseSensitive(j,key);return cJSON_IsString(v)?v->valuestring:NULL;}
static int numeric_id(const char *s){return *s&&strlen(s)<=16&&strspn(s,"0123456789")==strlen(s)&&strspn(s,"0")!=strlen(s);}
static int save_text(const char *id,const char *ext,const char *text){
 assert(numeric_id(id)&&!strcmp(ext,"json"));
 assert(!strstr(text,"private-marker"));
 if(!strcmp(id,"21"))assert(strstr(text,"cover.jpg"));
 song_calls++;return 1;
}
/* production song rows */
static int fetch(const char *url,struct sink *s,long seconds){(void)seconds;const char *body=NULL;char ids[1024];
 if(offline)return 0;
 if(strstr(url,"account/get")){
  assert(!request_post);
  body=logged?"{\"code\":200,\"profile\":{\"userId\":123,\"nickname\":\"测试账号\"}}":"{\"code\":200,\"profile\":null}";
 }
 else if(!strcmp(url,"https://music.163.com/api/v3/discovery/recommend/songs")){
  assert(logged&&s->max==META_MAX&&seconds==35&&request_post&&!*request_post);
  daily_requests++;body=daily_fixture;
 }
 else if(strstr(url,"qrcode/unikey"))body="{\"code\":200,\"unikey\":\"fixture_key_123456\"}";
 else if(strstr(url,"qrcode/client/login")){qr_requests++;snprintf(ids,sizeof(ids),"{\"code\":%d}",qr_code);body=ids;}
 else if(strstr(url,"song/like/get")){strcpy(ids,"{\"code\":200,\"ids\":[");for(int i=1;i<=23;i++){char n[32];snprintf(n,sizeof(n),"%s%d",i>1?",":"",i);strcat(ids,n);}strcat(ids,"]}");body=ids;}
 else if(strstr(url,"v3/song/detail"))body="{\"code\":200,\"songs\":[{\"id\":1}]}";
 else if(strstr(url,"radio/like")){seen_like++;assert(strstr(url,"trackId=1&like=true"));body="{\"code\":200}";}
 else if(strstr(url,"user/playlist"))body="{\"code\":200,\"more\":false,\"playlist\":[{\"id\":99,\"name\":\"收藏歌单\",\"subscribed\":true,\"trackCount\":23}]}";
 else if(!strcmp(url,"https://music.163.com/api/album/sublist?limit=20&offset=20")||
         !strcmp(url,"https://music.163.com/api/v1/album/765")){
  assert(!request_post);album_requests++;body=album_fixture;
 }
 assert(body);s->data=strdup(body);s->size=strlen(body);return 1;
}
#include "cloud_account.inc"
static void web(const char *request,int status){
 int f[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,f));pid_t p=fork();assert(p>=0);
 if(!p){close(f[0]);verify_request(f[1],"/test-nonce/","127.0.0.1:1234");close(f[1]);_exit(0);}
 close(f[1]);assert(write(f[0],request,strlen(request))==(ssize_t)strlen(request));shutdown(f[0],SHUT_WR);
 char reply[8192]={0};int n=read(f[0],reply,sizeof(reply)-1);assert(n>0);char code[32];snprintf(code,sizeof(code),"HTTP/1.1 %d ",status);assert(!strncmp(reply,code,strlen(code)));
 close(f[0]);int st;assert(waitpid(p,&st,0)==p&&WIFEXITED(st));
}
int main(void){
 assert(account_command("account",""));assert(account_command("favorites","20"));assert(song_calls==1);
 assert(account_command("favorites","40"));assert(song_calls==1);assert(!account_command("favorites","-1"));
 char daily[2048]="{\"code\":200,\"data\":{\"dailySongs\":[null,{\"id\":-1},";
 for(int i=1;i<=20;i++){char item[80];snprintf(item,sizeof(item),"{\"id\":%d,\"name\":\"Track %d\"},",i,i);strcat(daily,item);}
 strcat(daily,"{\"id\":21,\"name\":\"晚风\",\"dt\":90000,\"ar\":[{\"name\":\"歌手\"}],\"al\":{\"picUrl\":\"cover.jpg\"},\"reason\":\"private-marker\"}]}}");
 daily_fixture=daily;
 assert(!account_command("daily","-1")&&!account_command("daily","20&x=1"));
 assert(!account_command("daily","1")&&!account_command("daily","100020")&&!daily_requests);
 assert(account_command("daily","0")&&song_calls==21);
 assert(account_command("daily","20")&&song_calls==22);
 assert(account_command("daily","40")&&song_calls==22);
 daily_fixture="{\"code\":200,\"data\":{\"dailySongs\":[]}}";
 assert(account_command("daily","0")&&song_calls==22);
 daily_fixture="{\"code\":200,\"data\":{}}";
 assert(!account_command("daily","0")&&!strcmp(err,"collection_request_failed"));
 daily_fixture="{\"code\":200,\"data\":{\"dailySongs\":[null]}}";
 assert(!account_command("daily","0")&&!strcmp(err,"collection_request_failed"));
 daily_fixture="{\"code\":301}";
 assert(!account_command("daily","0")&&!strcmp(err,"login_required"));
 daily_fixture="{\"code\":302}";
 assert(!account_command("daily","0")&&!strcmp(err,"login_required"));
 int before=daily_requests;
 assert(!account_command("albums","-1")&&!account_command("albums","1"));
 assert(!account_command("album","../7:0")&&!account_command("album","765:20&x"));
 assert(!account_command("album","765")&&!account_command("album","0:0")&&!album_requests);
 album_fixture="{\"code\":200,\"data\":[{\"id\":765,\"size\":21,\"name\":\"收藏专辑\",\"artists\":[{\"name\":\"演唱者\"}],\"picUrl\":\"http://p1.music.126.net/cover.jpg\"}],\"count\":43}";
 assert(account_command("albums","20")&&!access(ALBUM_META "/765.cover",R_OK));
 album_fixture="{\"code\":200,\"albums\":[{\"id\":766,\"name\":\"新作\",\"artist\":{\"name\":\"制作人\"}}],\"hasMore\":true}";
 assert(account_command("albums","20"));
 album_fixture="{\"code\":200,\"data\":{}}";assert(!account_command("albums","20"));
 char album[2048]="{\"code\":200,\"songs\":[null,";
 for(int i=1;i<=20;i++){char item[80];snprintf(item,sizeof(item),"{\"id\":%d,\"name\":\"Track %d\"},",i,i);strcat(album,item);}
 strcat(album,"{\"id\":22,\"name\":\"终曲\",\"dt\":80000,\"ar\":[{\"name\":\"乐队\"}],\"reason\":\"private-marker\"}]}");
 album_fixture=album;int saved=song_calls;
 assert(account_command("album","765:0")&&song_calls==saved+20);
 assert(account_command("album","765:20")&&song_calls==saved+21);
 assert(account_command("album","765:40")&&song_calls==saved+21);
 album_fixture="{\"code\":302}";
 assert(!account_command("album","765:0")&&!strcmp(err,"login_required"));
 assert(album_requests==7);
 assert(!account_command("playlist","../../etc:0"));assert(!account_command("like","1&x=2"));assert(!seen_like);
 assert(account_command("like","1"));assert(seen_like==1);assert(account_command("liked","1"));assert(account_command("playlists","0"));
 offline=1;assert(!account_command("account",""));assert(!strcmp(err,"account_unavailable"));offline=0;
 logged=0;assert(!account_command("favorites","0"));assert(!strcmp(err,"login_required"));
 assert(!account_command("daily","0")&&!strcmp(err,"login_required")&&daily_requests==before);
 assert(account_command("login",""));struct stat st;assert(!stat(ACCOUNT "/qr-key",&st)&&!(st.st_mode&077));
 assert(account_command("login-poll",""));
 qr_code=8821;assert(account_command("login-poll",""));assert(!access(ACCOUNT "/verify-required",R_OK));
 assert(account_command("account","")); /* pending verification survives UI restart */
 int prior=qr_requests;assert(account_command("login-poll",""));assert(qr_requests==prior);
 web("GET /test-nonce/state HTTP/1.1\r\nHost: evil.test\r\n\r\n",403);
 web("GET /wrong/state HTTP/1.1\r\nHost: 127.0.0.1:1234\r\n\r\n",404);
 const char *proof="{\"validate\":\"human-proof-fixture-12345\"}";char request[1024];
 snprintf(request,sizeof(request),"POST /test-nonce/proof HTTP/1.1\r\nHost: 127.0.0.1:1234\r\nOrigin: http://evil.test\r\nContent-Type: application/json\r\nContent-Length: %zu\r\n\r\n%s",strlen(proof),proof);web(request,403);
 assert(access(ACCOUNT "/secure-captcha",F_OK));
 snprintf(request,sizeof(request),"POST /test-nonce/proof HTTP/1.1\r\nHost: 127.0.0.1:1234\r\nOrigin: http://127.0.0.1:1234\r\nContent-Type: application/json\r\nContent-Length: %zu\r\n\r\n%s",strlen(proof),proof);web(request,200);
 assert(!stat(ACCOUNT "/secure-captcha",&st)&&!(st.st_mode&077));web(request,409);
 qr_code=803;assert(account_command("login-poll",""));assert(qr_requests==prior+1);
 assert(access(ACCOUNT "/secure-captcha",F_OK)&&access(ACCOUNT "/verify-required",F_OK)&&access(ACCOUNT "/qr-key",F_OK));
 char state[24];assert(private_read("qr-state",state,sizeof(state))&&!strcmp(state,"803"));
 assert(account_command("logout",""));assert(access(ACCOUNT "/qr-key",F_OK));
 assert(account_command("login",""));assert(auth_file("verify-required","8821"));assert(start_verification());
 return 0;
}
"""
   src=(ROOT/'tools/pan/cloud_music.c').read_text(encoding='utf-8')
   rows=src[src.index('static void field('):src.index('static int search_rows(')]
   code=code.replace('/* production song rows */',rows)
   c=Path(td)/'test.c';c.write_text(code,encoding='utf-8')
   binary=Path(td)/'test'
   subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-fsanitize=address,undefined','-D_DARWIN_C_SOURCE','-DCLOUD_HOST_TEST','-DACCOUNT="'+td+'"','-I'+str(ROOT/'tools/pan'),'-I'+str(ROOT/'build/pan-r22/cjson-1.7.19'),str(c),str(ROOT/'build/pan-r22/cjson-1.7.19/cJSON.c'),'-lcurl','-o',str(binary)],check=True)
   run=subprocess.run([str(binary)],check=True,capture_output=True,text=True)
   self.assertIn('page\t20\t23',run.stdout)
   self.assertIn('page\t0\t21\n1\t0\tTrack 1\t\n',run.stdout)
   self.assertIn('page\t20\t21\n21\t90000\t晚风\t歌手\npage\t40\t21\npage\t0\t0\n',run.stdout)
   self.assertIn('page\t20\t43\n765\t21\t收藏专辑\t演唱者\n',run.stdout)
   self.assertIn('page\t20\t22\n766\t0\t新作\t制作人\n',run.stdout)
   self.assertIn('page\t20\t21\n22\t80000\t终曲\t乐队\npage\t40\t21\n',run.stdout)
   self.assertNotIn('private-marker',run.stdout+run.stderr)
   self.assertIn('测试账号',run.stdout)
   self.assertIn('logged_out',run.stdout)
   url=next(line.split('\t',1)[1] for line in run.stdout.splitlines() if line.startswith('verify\t'))
   with urllib.request.urlopen(url,timeout=5) as response:
    html=response.read().decode()
    self.assertIn('https://cstaticdun.126.net/load.min.js',html)
    self.assertIn('initNECaptcha',html)
    self.assertNotIn('MUSIC_U',html)
   (Path(td)/'verify-route').unlink()
if __name__=='__main__':unittest.main()
