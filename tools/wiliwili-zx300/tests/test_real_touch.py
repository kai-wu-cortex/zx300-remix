#!/usr/bin/env python3
"""Replay captured physical Himax gestures through the actual SDL reducer."""
from pathlib import Path
import subprocess,tempfile
r=Path(__file__).resolve().parents[3]
s=(r/'tools/wiliwili-zx300/sdl_touch.inc').read_text();s=s[s.index('static int zx_touch_fd'):s.index('static int ZX300_OpenTouch')]
h='''#include <assert.h>
#include <linux/input.h>
#include <math.h>
typedef unsigned Uint32;typedef int SDL_Window;
#define zx_diag_log(...) ((void)0)
#define SDL_FALSE 0
#define SDL_TRUE 1
#define SDL_clamp(x,a,b) ((x)<(a)?(a):(x)>(b)?(b):(x))
static int downs,ups,moves;static float px,py;
static void SDL_SendTouch(int id,int f,SDL_Window*w,int down,float x,float y,float p){if(down)downs++;else ups++;px=x;py=y;}
static void SDL_SendTouchMotion(int id,int f,SDL_Window*w,float x,float y,float p){moves++;px=x;py=y;}
'''
paths=['evidence/artist-r16.3/slow-raw-touch.txt','evidence/touch-r16.2/raw-touch-live.txt']
for path in paths:
 rows=[]
 for line in (r/path).read_text().splitlines():
  q=line.split()
  if len(q)==4:
   try:rows.append(tuple(map(int,q[1:])))
   except ValueError:pass
 rows=rows[:5000]
 assert any(t==3 and c==53 for t,c,v in rows)
 assert not any(t==3 and c in (0,1) for t,c,v in rows), 'fixture must use real MT-only coordinates'
 arr=','.join('{%d,%d,%d}'%q for q in rows)
 t='''
int rows[][3]={ROWS};
int main(void){int x=0,y=0,down=0,expected_downs=0,observed=0;
 for(unsigned i=0;i<sizeof(rows)/sizeof(rows[0]);i++){
  int type=rows[i][0],code=rows[i][1],v=rows[i][2];
  if(type==EV_ABS&&code==ABS_MT_POSITION_X)x=v;
  if(type==EV_ABS&&code==ABS_MT_POSITION_Y)y=v;
  if(type==EV_KEY&&code==BTN_TOUCH){if(v&&!down)expected_downs++;down=!!v;}
  struct input_event e={0};e.type=type;e.code=code;e.value=v;ZX300_ConsumeTouch(0,&e);
  if(type==EV_SYN&&code==SYN_REPORT){if(down){assert(fabsf(px-SDL_clamp(x/959.f,0,1))<.001f);assert(fabsf(py-SDL_clamp(y/1599.f,0,1))<.001f);observed++;}ZX300_BeginTouchFrame(0);}
 }
 assert(downs==expected_downs&&observed>100&&moves>30);return 0;
}'''.replace('ROWS',arr)
 with tempfile.TemporaryDirectory() as td:
  p=Path(td);(p/'test.c').write_text(h+s+t)
  subprocess.run(['cc','-std=c99',str(p/'test.c'),'-lm','-o',str(p/'test')],check=True)
  subprocess.run([str(p/'test')],check=True)
 print('Physical MT-only capture passed:',path,len(rows),'events')
