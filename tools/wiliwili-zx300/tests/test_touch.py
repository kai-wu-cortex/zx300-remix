#!/usr/bin/env python3
"""Compile and exercise the actual input reducer, independent of Mali/evdev."""
from pathlib import Path
import subprocess,tempfile
root=Path(__file__).resolve().parents[3]
s=(root/'tools/wiliwili-zx300/sdl_touch.inc').read_text()
s=s[s.index('static int zx_touch_fd'):s.index('static int ZX300_OpenTouch')]
h='''#include <assert.h>
#include <linux/input.h>
#include <math.h>
#include <stdint.h>
typedef unsigned Uint32;typedef int SDL_Window;
#define zx_diag_log(...) ((void)0)
#define SDL_FALSE 0
#define SDL_TRUE 1
#define SDL_clamp(x,a,b) ((x)<(a)?(a):(x)>(b)?(b):(x))
static int downs,ups,moves;static float px,py;
static void SDL_SendTouch(int id,int finger,SDL_Window*w,int down,float x,float y,float p){if(down)downs++;else ups++;px=x;py=y;}
static void SDL_SendTouchMotion(int id,int finger,SDL_Window*w,float x,float y,float p){moves++;px=x;py=y;}
'''
t='''
static int event(int type,int code,int value){struct input_event e={0};e.type=type;e.code=code;e.value=value;return ZX300_ConsumeTouch(0,&e);}
int main(void){
 zx_touch_min_x=100;zx_touch_range_x=1000;zx_touch_min_y=200;zx_touch_range_y=1600;
 event(EV_ABS,ABS_X,600);event(EV_ABS,ABS_Y,1000);event(EV_KEY,BTN_TOUCH,1);
 assert(event(EV_SYN,SYN_REPORT,0)==1);assert(downs==1&&ups==0&&fabsf(px-.5)<.001&&fabsf(py-.5)<.001);
 event(EV_ABS,ABS_X,1100);event(EV_ABS,ABS_Y,1800);assert(!event(EV_SYN,SYN_REPORT,0));assert(moves==1&&px==1&&py==1);
 ZX300_BeginTouchFrame(0);event(EV_KEY,BTN_TOUCH,0);assert(event(EV_SYN,SYN_REPORT,0)==1);assert(ups==1);
 /* Each edge forces a pump boundary, including a queued down/up short tap. */
 event(EV_KEY,BTN_TOUCH,1);assert(event(EV_SYN,SYN_REPORT,0)==1);event(EV_KEY,BTN_TOUCH,0);assert(event(EV_SYN,SYN_REPORT,0)==1);assert(downs==2&&ups==2);
 event(EV_KEY,BTN_TOUCH,1);event(EV_SYN,SYN_REPORT,0);assert(event(EV_SYN,SYN_DROPPED,0)==1);assert(ups==3);
 event(EV_KEY,BTN_TOUCH,1);event(EV_SYN,SYN_REPORT,0);assert(downs==3);event(EV_KEY,BTN_TOUCH,0);event(EV_SYN,SYN_REPORT,0);
 event(EV_ABS,ABS_X,-100);event(EV_ABS,ABS_Y,9000);event(EV_KEY,BTN_TOUCH,1);event(EV_SYN,SYN_REPORT,0);assert(downs==4&&px==0&&py==1);
 /* Final motion and release in one pump must expose a drag before END. */
 ZX300_BeginTouchFrame(0);event(EV_ABS,ABS_X,600);event(EV_ABS,ABS_Y,1000);
 event(EV_KEY,BTN_TOUCH,0);assert(event(EV_SYN,SYN_REPORT,0)==1);
 assert(ups==3&&zx_touch_pending_up&&px==.5f&&py==.5f);
 assert(ZX300_BeginTouchFrame(0)==1);assert(ups==4&&!zx_touch_sent);
 /* No extra motion from stationary reports; release is not delayed. */
 event(EV_KEY,BTN_TOUCH,1);event(EV_SYN,SYN_REPORT,0);ZX300_BeginTouchFrame(0);
 int oldmoves=moves;event(EV_SYN,SYN_REPORT,0);assert(moves==oldmoves);
 event(EV_KEY,BTN_TOUCH,0);event(EV_SYN,SYN_REPORT,0);assert(ups==5&&!zx_touch_pending_up);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d);(p/'test.c').write_text(h+s+t)
 subprocess.run(['cc','-std=c99',str(p/'test.c'),'-lm','-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
print('Touch reducer: calibrated coordinates, press/move/release, queued short taps, final drag before release, stationary reports, lost-event recovery, clamp: passed')
