#!/usr/bin/env python3
"""Exercise the actual pump with a pipe-backed event queue and SDL stand-ins."""
from pathlib import Path
import subprocess,tempfile
r=Path(__file__).resolve().parents[3]
s='\n'.join(line for line in (r/'tools/wiliwili-zx300/sdl_touch.inc').read_text().splitlines() if not line.startswith('#include'))
h=r'''
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <linux/input.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef unsigned Uint32;typedef int Sint32;typedef int SDL_Window;
struct SDL_VideoDevice {SDL_Window *windows;};
#define _THIS struct SDL_VideoDevice *_this
#define zx_diag_log(...) ((void)0)
#define SDL_FALSE 0
#define SDL_TRUE 1
#define SDL_TOUCH_DEVICE_DIRECT 1
#define SDL_clamp(x,a,b) ((x)<(a)?(a):(x)>(b)?(b):(x))
#define SDL_snprintf snprintf
#define SDL_memset memset
#define SDL_Log(...) ((void)0)
static int locked,held,downs,ups,moves;
static int fake_ioctl(int fd,unsigned long request,void*arg){if(_IOC_NR(request)==_IOC_NR(EVIOCGKEY(1))){memset(arg,0,_IOC_SIZE(request));if(held)((unsigned char*)arg)[BTN_TOUCH/8]|=1<<(BTN_TOUCH%8);}return 0;}
#define ioctl(fd,r,a) fake_ioctl(fd,r,(void*)(intptr_t)(a))
static void SDL_SendTouch(int id,int finger,SDL_Window*w,int down,float x,float y,float p){if(down)downs++;else ups++;}
static void SDL_SendTouchMotion(int id,int finger,SDL_Window*w,float x,float y,float p){moves++;}
static int SDL_GetHintBoolean(const char*s,int fallback){return locked;}
static char *SDL_getenv(const char*s){return "1";}
static Uint32 SDL_GetTicks(void){return 100;}
static int SDL_AddTouch(int id,int type,const char*s){return 0;}
static void SDL_DelTouch(int id){}
'''
t=r'''
static void event(int fd,int type,int code,int value){struct input_event e={0};e.type=type;e.code=code;e.value=value;assert(write(fd,&e,sizeof(e))==sizeof(e));}
static void contact(int fd,int down){event(fd,EV_KEY,BTN_TOUCH,down);event(fd,EV_SYN,SYN_REPORT,0);}
int main(void){int p[2];assert(!pipe2(p,O_NONBLOCK));zx_touch_fd=p[0];SDL_Window w=0;struct SDL_VideoDevice d={&w};
 contact(p[1],1);ZX300_PumpTouch(&d);assert(downs==1);
 locked=1;ZX300_PumpTouch(&d);assert(ups==1&&!zx_touch_sent);
 contact(p[1],0);contact(p[1],1);contact(p[1],0);ZX300_PumpTouch(&d);assert(downs==1&&ups==1); /* locked taps drained */
 locked=0;held=1;ZX300_PumpTouch(&d);assert(zx_touch_dropped);
 event(p[1],EV_ABS,ABS_X,500);event(p[1],EV_SYN,SYN_REPORT,0);ZX300_PumpTouch(&d);assert(downs==1); /* held finger cannot become a tap */
 held=0;contact(p[1],0);ZX300_PumpTouch(&d);assert(!zx_touch_dropped);
 contact(p[1],1);contact(p[1],0);ZX300_PumpTouch(&d);assert(downs==2&&ups==1);ZX300_PumpTouch(&d);assert(ups==2);
 close(p[1]);ZX300_QuitTouch();puts("touch lock drain, release, held-finger suppression and resumed taps: PASS");}
'''
with tempfile.TemporaryDirectory() as td:
 p=Path(td);(p/'test.c').write_text(h+s+t)
 subprocess.run(['cc','-std=c11',str(p/'test.c'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
