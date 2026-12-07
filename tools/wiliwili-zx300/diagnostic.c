/* SPDX-License-Identifier: MIT. On-device validation, not installed persistently. */
#include <alsa/asoundlib.h>
#include <linux/input.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(int argc,char**argv){
 if(argc>=2){int key=atoi(argv[1]);if(key!=115&&key!=114&&key!=28&&key!=116)return 2;
 for(int i=0;i<32;i++){char p[64],n[64]={0};snprintf(p,sizeof(p),"/dev/input/event%d",i);int fd=open(p,O_RDWR);if(fd<0)continue;ioctl(fd,EVIOCGNAME(sizeof(n)),n);if(strcmp(n,"icx_key")){close(fd);continue;}
 struct input_event ev[2]={{.type=EV_KEY,.code=key,.value=1},{.type=EV_SYN,.code=SYN_REPORT}};
 if(write(fd,ev,sizeof(ev))!=sizeof(ev))return 3;usleep(argc==3?2000000:80000);ev[0].value=0;if(write(fd,ev,sizeof(ev))!=sizeof(ev))return 3;close(fd);return 0;}return 2;}
 snd_ctl_t*c;if(snd_ctl_open(&c,"hw:0",0)<0)return 2;
 const char* names[]={"master volume","master gain","analog playback mute","analog input device","output device","headphone amp","playback mute","digital playback mute","headphone mute"};
 for(unsigned i=0;i<sizeof(names)/sizeof(names[0]);i++){snd_ctl_elem_value_t*v;snd_ctl_elem_info_t*info;snd_ctl_elem_value_alloca(&v);snd_ctl_elem_info_alloca(&info);snd_ctl_elem_value_set_interface(v,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_value_set_name(v,names[i]);snd_ctl_elem_info_set_interface(info,SND_CTL_ELEM_IFACE_MIXER);snd_ctl_elem_info_set_name(info,names[i]);if(snd_ctl_elem_info(c,info)<0||snd_ctl_elem_read(c,v)<0)continue;int t=snd_ctl_elem_info_get_type(info);long val=t==SND_CTL_ELEM_TYPE_ENUMERATED?snd_ctl_elem_value_get_enumerated(v,0):snd_ctl_elem_value_get_integer(v,0);printf("%s=%ld\n",names[i],val);}
 snd_ctl_close(c);return 0;
}
