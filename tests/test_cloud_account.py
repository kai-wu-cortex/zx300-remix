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
struct sink {char *data;size_t size,max;};
static const char *err;
static int offline=0;
static int logged=1,song_calls,seen_like,qr_code=801,qr_requests;
static int account_ready(void){return 1;}
static const char *str(const cJSON *j,const char *key){cJSON *v=cJSON_GetObjectItemCaseSensitive(j,key);return cJSON_IsString(v)?v->valuestring:NULL;}
static int numeric_id(const char *s){return *s&&strlen(s)<=16&&strspn(s,"0123456789")==strlen(s)&&strspn(s,"0")!=strlen(s);}
static void field(const char *s){if(s)fputs(s,stdout);}
static int song_rows(cJSON *s){song_calls++;assert(cJSON_GetArraySize(s)==1);return 1;}
static int fetch(const char *url,struct sink *s,long seconds){(void)seconds;const char *body=NULL;char ids[1024];
 if(offline)return 0;
 if(strstr(url,"account/get"))body=logged?"{\"code\":200,\"profile\":{\"userId\":123,\"nickname\":\"测试账号\"}}":"{\"code\":200,\"profile\":null}";
 else if(strstr(url,"qrcode/unikey"))body="{\"code\":200,\"unikey\":\"fixture_key_123456\"}";
 else if(strstr(url,"qrcode/client/login")){qr_requests++;snprintf(ids,sizeof(ids),"{\"code\":%d}",qr_code);body=ids;}
 else if(strstr(url,"song/like/get")){strcpy(ids,"{\"code\":200,\"ids\":[");for(int i=1;i<=23;i++){char n[32];snprintf(n,sizeof(n),"%s%d",i>1?",":"",i);strcat(ids,n);}strcat(ids,"]}");body=ids;}
 else if(strstr(url,"v3/song/detail"))body="{\"code\":200,\"songs\":[{\"id\":1}]}";
 else if(strstr(url,"radio/like")){seen_like++;assert(strstr(url,"trackId=1&like=true"));body="{\"code\":200}";}
 else if(strstr(url,"user/playlist"))body="{\"code\":200,\"more\":false,\"playlist\":[{\"id\":99,\"name\":\"收藏歌单\",\"subscribed\":true,\"trackCount\":23}]}";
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
 assert(!account_command("playlist","../../etc:0"));assert(!account_command("like","1&x=2"));assert(!seen_like);
 assert(account_command("like","1"));assert(seen_like==1);assert(account_command("liked","1"));assert(account_command("playlists","0"));
 offline=1;assert(!account_command("account",""));assert(!strcmp(err,"account_unavailable"));offline=0;
 logged=0;assert(!account_command("favorites","0"));assert(!strcmp(err,"login_required"));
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
   c=Path(td)/'test.c';c.write_text(code)
   binary=Path(td)/'test'
   subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-fsanitize=address,undefined','-D_DARWIN_C_SOURCE','-DCLOUD_HOST_TEST','-DACCOUNT="'+td+'"','-I'+str(ROOT/'tools/pan'),'-I'+str(ROOT/'build/pan-r22/cjson-1.7.19'),str(c),str(ROOT/'build/pan-r22/cjson-1.7.19/cJSON.c'),'-lcurl','-o',str(binary)],check=True)
   run=subprocess.run([str(binary)],check=True,capture_output=True,text=True)
   self.assertIn('page\t20\t23',run.stdout)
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
