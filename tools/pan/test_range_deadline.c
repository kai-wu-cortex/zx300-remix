/* SPDX-License-Identifier: MIT. Exercise the worker with a virtual clock.
 * Never contact a CDN or wait for a real six-hour timeout. */
#define _DEFAULT_SOURCE
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>
#include <curl/curl.h>
#ifndef _WIN32
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#endif
#include "../native-cloud/stream_ranges.h"
#define ROOT "."
static int cancelled,stream_flac;
static char stream_path[512];
static bool last_download_retryable;
static const char *err;
static int publish_stream(size_t n,int s){(void)n;(void)s;return 1;}

static uint64_t tick, budgets[8];
static unsigned attempts;
static bool timeout, reject_option;
static char hold[560];
static bool inject_hold;
static void *transfer;
static curl_xferinfo_callback progress;
static char *test_getenv(const char *name){
 assert(!strcmp(name,"ZX300_STREAM_PAUSE"));
 return inject_hold?hold:NULL;
}
static long connect_s, low_speed, low_time;
static curl_sockopt_callback sockopt_cb;
static unsigned mss_calls;
static bool reject_interface, reject_mss;
static void fake_clock(struct timespec *t){
 t->tv_sec=(time_t)(tick/1000);t->tv_nsec=(long)(tick%1000)*1000000;
}
static CURLcode set_option(CURLoption key,...){
 va_list args;va_start(args,key);
 switch(key){
 case CURLOPT_XFERINFODATA:transfer=va_arg(args,void *);break;
 case CURLOPT_XFERINFOFUNCTION:progress=va_arg(args,curl_xferinfo_callback);break;
 case CURLOPT_INTERFACE:
  assert(!strcmp(va_arg(args,char*),"bnep0"));break;
 case CURLOPT_SOCKOPTFUNCTION:
  sockopt_cb=va_arg(args,curl_sockopt_callback);break;
 case CURLOPT_CONNECTTIMEOUT:connect_s=va_arg(args,long);break;
 case CURLOPT_LOW_SPEED_LIMIT:low_speed=va_arg(args,long);break;
 case CURLOPT_LOW_SPEED_TIME:low_time=va_arg(args,long);break;
 case CURLOPT_TIMEOUT_MS:
  assert(attempts<8);budgets[attempts]=(uint64_t)va_arg(args,long);break;
 default:break;
 }
 va_end(args);
 if(reject_interface&&key==CURLOPT_INTERFACE)return CURLE_UNKNOWN_OPTION;
 return reject_option&&key==CURLOPT_TIMEOUT_MS?CURLE_UNKNOWN_OPTION:CURLE_OK;
}
static CURLcode perform(void){
 assert(attempts<8&&budgets[attempts]>0);
 if(inject_hold&&!attempts){
  FILE *marker=fopen(hold,"w");assert(marker&&!fclose(marker));
  tick+=70;attempts++;
  assert(progress&&transfer&&progress(transfer,0,0,0,0));
  return CURLE_ABORTED_BY_CALLBACK;
 }
 tick+=timeout?budgets[attempts]:37;
 ++attempts;
 return timeout?CURLE_OPERATION_TIMEDOUT:CURLE_RECV_ERROR;
}
#define clock_gettime(id,t) fake_clock(t)
static void fake_sleep(unsigned us){
 tick+=us/1000;
 if(inject_hold){
  assert(attempts==1&&us==100000);
  tick+=2200000;
  assert(!unlink(hold));inject_hold=false;
 }
}
#define usleep fake_sleep
#define getenv test_getenv
#undef curl_easy_setopt
#define curl_easy_setopt(c,k,v) ((void)(c),set_option((k),(v)))
#define curl_easy_perform(c) perform()
#define curl_easy_init() ((CURL*)&tick)
#define curl_easy_cleanup(c) ((void)(c))
/* The fake curl handle opens no network sockets, including on hosts that
 * lack TCP_MAXSEG. Model both a successful and a rejected setsockopt. */
#ifndef TCP_MAXSEG
#define TCP_MAXSEG 2
#endif
static int fake_setsockopt(curl_socket_t fd,int level,int key,const void*value,size_t size){
 assert(fd==17&&level==IPPROTO_TCP&&key==TCP_MAXSEG);
 assert(size==sizeof(int)&&*(const int*)value==960);
 ++mss_calls;
 return reject_mss?-1:0;
}
#define setsockopt fake_setsockopt
#include "pan_download_socket.h"
#include "range_download.h"

int main(int argc,char**argv){
 assert(argc==2);
 snprintf(stream_path,sizeof(stream_path),"%s",argv[1]);
 FILE *f=fopen(stream_path,"w+b");assert(f);
 /* A small file retains the half-hour budget. Retries share the same clock. */
 assert(!fetch_ranges("fixture",f,1024));
 assert(!sockopt_cb); /* MP3 */
 assert(connect_s==15&&low_speed==512&&low_time==20);
 assert(attempts==8&&budgets[0]==1800000);
 for(unsigned i=1;i<8;i++)assert(budgets[i]==budgets[i-1]-1037);
 assert(last_download_retryable);
 /* At 24 KiB/s, 96 MiB + one byte needs 4097 seconds plus 120 s. */
 timeout=true;attempts=0;tick=0;stream_flac=1;
 assert(!fetch_ranges("fixture",f,96u*1024*1024+1));
 assert(sockopt_cb&&sockopt_cb(NULL,17,CURLSOCKTYPE_ACCEPT)==CURL_SOCKOPT_OK&&!mss_calls);
 assert(sockopt_cb(NULL,17,CURLSOCKTYPE_IPCXN)==CURL_SOCKOPT_OK&&mss_calls==1);
 reject_mss=true;
 assert(sockopt_cb(NULL,17,CURLSOCKTYPE_IPCXN)==CURL_SOCKOPT_OK&&mss_calls==2);
 assert(attempts==1&&budgets[0]==4217000&&tick==budgets[0]);
 assert(!strcmp(err,"audio_download_timeout")&&!last_download_retryable);
 attempts=0;tick=0;sockopt_cb=NULL;reject_interface=true;
 assert(!fetch_ranges("fixture",f,CLOUD_AUDIO_MAX));
 assert(!sockopt_cb); /* no tuning when bnep0 selection fails */
 assert(attempts==1&&budgets[0]==21600000&&tick==budgets[0]);
 attempts=0;reject_option=true;
 assert(!fetch_ranges("fixture",f,1024)&&!attempts);
 /* A hold longer than the entire nominal timeout consumes no retry or
  * transfer budget. The next request still has all but 70 ms available. */
 snprintf(hold,sizeof(hold),"%s.paused",stream_path);
 tick=0;inject_hold=true;reject_option=false;
 assert(!fetch_ranges("fixture",f,1024));
 assert(!inject_hold&&attempts==2&&budgets[1]==1799930);
 assert(!strcmp(err,"audio_download_timeout")&&!last_download_retryable);
 fclose(f);
 return 0;
}
