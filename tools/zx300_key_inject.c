/* SPDX-License-Identifier: MIT -- bounded media-key test replay only */
#include <linux/input.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
static void event(int f,int type,int code,int value){struct input_event e={0};e.type=type;e.code=code;e.value=value;if(write(f,&e,sizeof(e))!=sizeof(e))exit(2);}
int main(int argc,char **argv){
 if(argc!=3)return 2;
 int key=atoi(argv[1]),count=atoi(argv[2]);
 if((key!=114&&key!=115&&key!=105&&key!=106&&key!=28)||count<1||count>120)return 2;
 int f=-1;
 for(int i=0;i<32;i++){char path[64],name[128]={0};snprintf(path,sizeof(path),"/dev/input/event%d",i);f=open(path,O_RDWR);if(f<0)continue;if(ioctl(f,EVIOCGNAME(sizeof(name)),name)>=0&&!strcmp(name,"icx_key"))break;close(f);f=-1;}
 if(f<0)return 2;
 for(int i=0;i<count;i++){event(f,EV_KEY,key,1);event(f,EV_SYN,SYN_REPORT,0);usleep(60000);event(f,EV_KEY,key,0);event(f,EV_SYN,SYN_REPORT,0);usleep(60000);}close(f);return 0;
}
