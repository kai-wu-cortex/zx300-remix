#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <sys/stat.h>
#define ROOT "/tmp/wiliwili-network-test"
static pid_t network_child,child;
static bool prepared;
static uint64_t clock_ms=1000;
static uint64_t ms(void){return clock_ms;}
static int forks,status_value;
static pid_t fake_fork(void){forks++;return 123;}
static pid_t fake_wait(pid_t p,int*s,int flags){*s=status_value;return p;}
#define fork fake_fork
#define waitpid fake_wait
#include "../network.h"
#undef fork
#undef waitpid
int main(void){
 assert(net_address("AA:bb:01:23:45:67"));assert(!net_address("AA:bb:01:23:45:67;"));assert(!net_address("../../etc/passwd"));
 assert(!net_start("anything",""));assert(!net_start("select","bad;command"));assert(forks==0);
 mkdir(ROOT,0700);assert(net_start("check",""));assert(network_child==123);assert(!net_start("check",""));
 status_value=0;net_poll();assert(!network_child&&net_online&&net_fresh());
 clock_ms+=20001;assert(!net_fresh());
 assert(net_start("check",""));status_value=1<<8;net_poll();assert(!net_online&&!net_fresh());
 char*s=net_json();assert(s);cJSON*j=cJSON_Parse(s);assert(j);assert(cJSON_IsFalse(cJSON_GetObjectItem(j,"online")));assert(!strcmp(cJSON_GetObjectItem(j,"operation")->valuestring,"check"));cJSON_Delete(j);free(s);
 prepared=true;assert(!net_start("check",""));prepared=false;child=1;assert(!net_start("connect",""));
 puts("Network jobs: fixed verbs/address validation, single-flight, success/failure, expiry, playback exclusion and JSON: passed");return 0;
}
