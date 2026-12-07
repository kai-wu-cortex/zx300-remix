#define _GNU_SOURCE
#include <assert.h>
#include <linux/input.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <unistd.h>
#include <time.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <arpa/inet.h>
#define BASE "/nonexistent-native-cloud-test"
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
static bool audio_idle(void){return true;}
static char cloud_prefix[80]="/capability/";
#include "service.h"
#include "http.h"
static void check_thumbnails(void){
 char path[512];mkdir(NCACHE,0700);snprintf(path,sizeof(path),NCACHE "/456.jpg");
 int fd=open(path,O_WRONLY|O_CREAT|O_EXCL,0600);assert(fd>=0);assert(write(fd,"fixture",7)==7);close(fd);
 unsigned art=native.art_revision,revision=native.revision;bool ready=native.art_ready;
 assert(!native_thumbnail("../456"));assert(!native_thumbnail(""));
 native.waiting=true;assert(!native_thumbnail("456"));native.waiting=false;
 native.jobs[4].pid=9999;assert(!native_thumbnail("456"));native.jobs[4].pid=0;
 assert(native_thumbnail("456"));assert(!strcmp(native.thumb_id,"456")&&native.thumb_revision==1);
 assert(native.art_revision==art&&native.revision==revision&&native.art_ready==ready&&native.index==0);
 assert(cJSON_GetArraySize(native.queue)==2);
 pid_t p=fork();assert(p>=0);if(!p)_exit(0);
 native.jobs[4].pid=p;strcpy(native.jobs[4].arg,"789");native.thumb_started=native.heartbeat=now();
 for(int i=0;i<100&&native.jobs[4].pid;i++){usleep(1000);native_tick();}
 assert(!native.jobs[4].pid&&!strcmp(native.thumb_id,"789")&&native.thumb_revision==2);
 assert(native.art_revision==art&&native.revision==revision&&native.art_ready==ready);
 cJSON*s=native_state();assert(nint(s,"thumbnailRevision")==2&&!strcmp(nstr(s,"thumbnailId"),"789"));cJSON_Delete(s);
 unlink(path);rmdir(NCACHE);
}
static void check(int server,int port,const char*request,int status){int c=socket(AF_INET,SOCK_STREAM,0);struct sockaddr_in a={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK),.sin_port=htons(port)};assert(!connect(c,(void*)&a,sizeof(a)));assert(write(c,request,strlen(request))==(ssize_t)strlen(request));cloud_accept(server,0);char out[8000]={0};assert(read(c,out,sizeof(out)-1)>0);int got=0;assert(sscanf(out,"HTTP/1.1 %d",&got)==1&&got==status);close(c);}
int main(void){signal(SIGPIPE,SIG_IGN);int s=socket(AF_INET,SOCK_STREAM|SOCK_NONBLOCK,0);struct sockaddr_in a={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};assert(!bind(s,(void*)&a,sizeof(a)));assert(!listen(s,8));socklen_t n=sizeof(a);getsockname(s,(void*)&a,&n);int port=ntohs(a.sin_port);
 check(s,port,"POST /wrong/open HTTP/1.1\r\nContent-Length: 0\r\n\r\n",403);
 check(s,port,"POST /capability/open HTTP/1.1\r\nContent-Length: 0\r\n\r\n",202);assert(native.active);
 check(s,port,"GET /capability/status HTTP/1.1\r\n\r\n",200);
 check(s,port,"POST /capability/action HTTP/1.1\r\nContent-Length: 999999\r\n\r\n",400);
 check(s,port,"POST /capability/action HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n",400);
 check(s,port,"POST /capability/action HTTP/1.1\r\nContent-Length: 2\r\n\r\n{}",409);
 cJSON*j=cJSON_Parse("{\"command\":\"play\",\"index\":0,\"queue\":[{\"id\":\"../x\"}]}");assert(!native_action(j));cJSON_Delete(j);
 j=cJSON_Parse("{\"command\":\"volume\",\"value\":121}");assert(!native_action(j));cJSON_Delete(j);
 native.queue=cJSON_Parse("[{\"id\":\"123\",\"name\":\"中文\",\"artist\":\"test\",\"duration\":1000}]");
 j=cJSON_Parse("{\"command\":\"enqueue\",\"song\":{\"id\":\"456\",\"name\":\"下一首\",\"artist\":\"test\",\"duration\":2000}}");assert(native_action(j));assert(cJSON_GetArraySize(native.queue)==2);cJSON_Delete(j);
 native.volume=31;native_key(115,0x10000);native_key(115,0x10000);assert(native.volume==32);native_key(115,0);native_key(35,1);native_key(114,1);assert(native.volume==32);native_key(114,0);native_key(35,0);
 check_thumbnails();native.heartbeat=now()-21000;native_tick();assert(!native.active);cJSON_Delete(native.queue);close(s);puts("native API: auth, framing, command validation, queue, isolated thumbnails and lease passed");return 0;}
