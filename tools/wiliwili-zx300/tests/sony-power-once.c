/* MIT. One balanced short press, gated to the expected idle Sony process. */
#include <linux/input.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(int argc,char**argv){
 if(argc!=2||atoi(argv[1])<2||!access("/tmp/zx300-wiliwili/active",F_OK))return 2;
 char path[80],name[80]={0};snprintf(path,sizeof(path),"/proc/%d/comm",atoi(argv[1]));FILE*fp=fopen(path,"r");
 if(!fp)return 2;int ok=fgets(name,sizeof(name),fp)&&!strncmp(name,"HgrmMediaPlayer",15);fclose(fp);if(!ok)return 2;
 int fd=open("/dev/input/event0",O_RDWR|O_CLOEXEC);memset(name,0,sizeof(name));
 if(fd<0||ioctl(fd,EVIOCGNAME(sizeof(name)),name)<0||strcmp(name,"mtk-kpd"))return 2;
 if(ioctl(fd,EVIOCGRAB,1))return 3;ioctl(fd,EVIOCGRAB,0);
 unsigned char bits[(KEY_MAX+8)/8]={0};if(ioctl(fd,EVIOCGKEY(sizeof(bits)),bits)<0||(bits[KEY_POWER/8]&(1<<(KEY_POWER%8))))return 3;
 struct input_event e[2]={{.type=EV_KEY,.code=KEY_POWER,.value=1},{.type=EV_SYN,.code=SYN_REPORT}};
 ssize_t n=write(fd,e,sizeof(e));usleep(60000);e[0].value=0;ssize_t up=write(fd,e,sizeof(e));close(fd);return n==sizeof(e)&&up==sizeof(e)?0:4;
}
