/* SPDX-License-Identifier: GPL-2.0-or-later
 * Himax protocol-A replay: MT coordinates only, matching real finger input. */
#include <linux/input.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
static void event(int fd,int type,int code,int value){struct input_event e={0};e.type=type;e.code=code;e.value=value;if(write(fd,&e,sizeof(e))!=sizeof(e))exit(2);}
/* The ZX300 driver maps raw coordinates by /2. Its advertised evdev maxima
 * are larger than the active panel, so scaling by EVIOCGABS misplaces taps. */
static void point(int fd,int x,int y,int mx,int my,int down){(void)mx;(void)my;event(fd,EV_ABS,ABS_MT_POSITION_X,x*2);event(fd,EV_ABS,ABS_MT_POSITION_Y,y*2);event(fd,EV_SYN,SYN_MT_REPORT,0);if(down>=0)event(fd,EV_KEY,BTN_TOUCH,down);event(fd,EV_SYN,SYN_REPORT,0);}
int main(int argc,char**argv){
 if(argc!=4 && argc!=6 && argc!=7)return 2;
 int x=atoi(argv[2]),y=atoi(argv[3]),x2=argc>=6?atoi(argv[4]):x,y2=argc>=6?atoi(argv[5]):y;
 if(x<0||x>479||x2<0||x2>479||y<0||y>799||y2<0||y2>799)return 2;
 if((argc==4 && strcmp(argv[1],"tap") && strcmp(argv[1],"tap-fast")) || (argc>=6 && strcmp(argv[1],"swipe")))return 2;
 int duration=argc==7?atoi(argv[6]):320;
 if(duration<32||duration>5000)return 2;
 int fd=open("/dev/input/event1",O_RDWR);struct input_absinfo a,b;
 if(fd<0||ioctl(fd,EVIOCGABS(ABS_MT_POSITION_X),&a)||ioctl(fd,EVIOCGABS(ABS_MT_POSITION_Y),&b))return 2;
 point(fd,x,y,a.maximum,b.maximum,1);usleep(!strcmp(argv[1],"tap-fast")?15000:120000);
 if(argc>=6){int steps=duration/16;for(int i=1;i<=steps;i++){point(fd,x+(x2-x)*i/steps,y+(y2-y)*i/steps,a.maximum,b.maximum,-1);usleep(duration*1000/steps);}}
 point(fd,x2,y2,a.maximum,b.maximum,0);usleep(500000);close(fd);return 0;
}
