/* MIT. Bounded r7 test: only when its supervisor owns the power input. */
#include <linux/input.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
static int emit(int f,int type,int code,int value){struct input_event e={0};e.type=type;e.code=code;e.value=value;return write(f,&e,sizeof(e))==sizeof(e)?0:-1;}
int main(void){
 if(access("/tmp/zx300-wiliwili/active",F_OK))return 2;
 int f=open("/dev/input/event0",O_RDWR|O_CLOEXEC);char name[80]={0};
 if(f<0||ioctl(f,EVIOCGNAME(sizeof(name)),name)<0||strcmp(name,"mtk-kpd"))return 2;
 if(ioctl(f,EVIOCGRAB,1)==0){ioctl(f,EVIOCGRAB,0);close(f);return 3;}
 if(errno!=EBUSY){close(f);return 3;}
 int rc=emit(f,EV_KEY,KEY_POWER,1)|emit(f,EV_SYN,SYN_REPORT,0);
 usleep(60000);rc|=emit(f,EV_KEY,KEY_POWER,0);rc|=emit(f,EV_SYN,SYN_REPORT,0);close(f);return rc?4:0;
}
