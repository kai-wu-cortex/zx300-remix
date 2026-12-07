"""Replay rapid touch targets through the production dispatch blocks."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'sources/astrapod'


class TouchNavigationTests(unittest.TestCase):
    def test_projected_stop_tolerance(self):
        source = (SRC / 'apps-ipod/screens/covers/carousel.c').read_text()
        stop = source[source.index('static bool flow_close_to_rest(void)'):]
        stop = stop[:stop.index('#endif')]
        body = r'''
#include <stdlib.h>
#include <assert.h>
#include "stock_motion.h"
struct stock_pose ultra_flow_pose(bool l,int r,struct stock_pose p,uint32_t t){(void)l;(void)r;(void)t;return p;}
uint32_t ultra_flow_length(bool l){(void)l;return 1000000;}
int ultra_flow_scroll(uint32_t t){return stock_progress(t,1000000,false);}
static bool ultra_flow_on;
static struct stock_flow flow_row;
static int flow_count,target;
struct flow_card {int id;struct stock_edge edge[2];};
static struct flow_card flow_cards[STOCK_MAX_VISIBLE];
STOP
static void sample(unsigned now){
 struct stock_visible v[STOCK_MAX_VISIBLE];
 flow_count=stock_sample(&flow_row,now,v);
 for(int i=0;i<flow_count;i++){flow_cards[i].id=v[i].album;stock_project(v[i].pose,flow_cards[i].edge);}
}
int main(void){
 for(int direction=-1;direction<=1;direction+=2){
  stock_init(&flow_row,20,10,0,false);target=10+direction;stock_scroll(&flow_row,direction,0);
  sample(100000);assert(!flow_close_to_rest());
  unsigned stop=0;
  for(unsigned t=100000;t<=1000000;t+=1000){sample(t);if(flow_close_to_rest()){stop=t;break;}}
  assert(stop>500000 && stop<950000);
  /* Retargeting an unfinished move must not snap to the new destination. */
  target+=direction;stock_scroll(&flow_row,direction,stop);sample(stop);assert(!flow_close_to_rest());
 }
 flow_count=0;assert(!flow_close_to_rest());
 return 0;
}
'''.replace('STOP', stop)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'test.c').write_text(body)
            subprocess.run(['cc', '-std=c99', '-DSONY_NWZX300',
                            '-fsanitize=address,undefined',
                            '-I', str(SRC / 'apps-ipod'),
                            '-I', str(SRC / 'apps-ipod/screens/covers'),
                            str(p / 'test.c'), '-o', str(p / 'test')], check=True)
            subprocess.run([str(p / 'test')], check=True)

    def test_absolute_targets_and_single_parent_paint(self):
        flow = (SRC / 'apps-ipod/screens/covers/carousel.c').read_text()
        click = flow[flow.index('static void flow_click(int direction)'):]
        click = click[:click.index('/* A physical step')]
        swipe = flow[flow.index('static void flow_touch_scroll('):]
        swipe = swipe[:swipe.index('#endif')]
        dispatch = flow[flow.index('        intptr_t touch_data = get_action_data();'):]
        dispatch = dispatch[:dispatch.index('#endif')]
        lists = (SRC / 'apps-ipod/widgets/list.c').read_text()
        hit = lists[lists.index('    intptr_t touch=get_action_data();'):]
        hit = hit[:hit.index('#endif')]
        harness = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdint.h>
#include "zx300-touch.h"
enum { ACTION_NONE, PF_SELECT, PF_TRACKLIST, ACTION_STD_OK=PF_SELECT,
       ACTION_STD_CONTEXT=9, pf_idle=0, pf_scrolling=1,
       STOCK_LEAVE=5, STOCK_ULTRA_LEAVE=6 };
static int target,center_index,number_of_slides=20,pf_state,retargets;
static int hit_album,button;
static bool reopening,art_owed;
static struct {int phase;} flow_row;
#define USEC_TIMER 10000u
static int fbound(int lo,int v,int hi){return v<lo?lo:v>hi?hi:v;}
static void note_prefetch_direction(int v){(void)v;}
static void stock_scroll(void *f,int v,unsigned t){(void)f;(void)v;(void)t;retargets++;}
static void start_animation(void){pf_state=pf_scrolling;retargets++;}
static bool flat_view(void){return false;}
static intptr_t get_action_data(void){return zx300_touch_data(230,300);}
static int flow_touch_album(int x,int y){(void)x;(void)y;return hit_album;}
CLICK
SWIPE
static void cover_tap(int album){hit_album=album;button=PF_SELECT;DISPATCH}
struct list {int selected_size,selected_item;};
static int row,paints;static bool moving,held,paint_was_held;
static int zxpod_list_touch(struct list *l,intptr_t d,int *a){(void)l;(void)d;(void)a;return row;}
static int list_render_touch_item(struct list *l,int x,int y){(void)l;(void)x;(void)y;return row;}
static bool gui_synclist_moving(struct list *l){(void)l;return moving;}
static void gui_synclist_select_item(struct list *l,int i){l->selected_item=i;}
static void list_render_settle(struct list *l){(void)l;moving=false;}
static bool ui_flush_inhibited(void){return held;}
static void ui_inhibit_flush(bool h){held=h;}
static void gui_synclist_draw(struct list *l){(void)l;paints++;paint_was_held=held;}
static bool list_tap(struct list *lists,int *actionptr){int action=*actionptr;HIT return false;}
int main(void){
 target=center_index=2;cover_tap(4);
 assert(target==4 && retargets==1 && button==ACTION_NONE);
 /* The old centre has not caught up. Repeated taps must not advance 4->6. */
 cover_tap(4);cover_tap(4);assert(target==4 && retargets==1);
 center_index=3;cover_tap(1);assert(target==1 && retargets==2);
 cover_tap(-1);assert(target==1 && retargets==2 && button==ACTION_NONE);
 center_index=target;pf_state=pf_idle;cover_tap(target);assert(button==PF_SELECT);
 /* A contact's displacement is absolute; packets must not accumulate. */
 target=center_index=5;pf_state=pf_idle;retargets=0;unsigned sequence=~0u;int base=0;
 flow_touch_scroll(zx300_swipe_data(1,50),&sequence,&base);assert(target==6 && retargets==1);
 flow_touch_scroll(zx300_swipe_data(1,90),&sequence,&base);assert(target==6 && retargets==1);
 flow_touch_scroll(zx300_swipe_data(1,155),&sequence,&base);assert(target==7 && retargets==2);
 flow_touch_scroll(zx300_swipe_data(1,0),&sequence,&base);assert(target==5);
 flow_touch_scroll(zx300_swipe_data(2,-60),&sequence,&base);assert(target==4);
 for(int dy=-800;dy<=800;dy++){
  intptr_t d=zx300_swipe_data(0x1ffff,dy);
  assert(zx300_touch_is_swipe(d) && !zx300_touch_is_tap(d));
  assert((d>>24)==0 && zx300_swipe_id(d)==0x1ffff);
 }
 struct list l={1,2};int action=ACTION_STD_OK;row=2;list_tap(&l,&action);
 assert(paints==0);
 row=5;list_tap(&l,&action);assert(l.selected_item==5 && paints==1 && paint_was_held && !held);
 row=-1;assert(list_tap(&l,&action));assert(action==ACTION_NONE && paints==1);
 return 0;
}
'''.replace('CLICK', click).replace('SWIPE', swipe).replace('DISPATCH', dispatch).replace('HIT', hit)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'test.c').write_text(harness)
            subprocess.run(['cc', '-std=c99', '-fsanitize=address,undefined',
                            '-I', str(SRC / 'firmware/export'), str(p / 'test.c'),
                            '-o', str(p / 'test')], check=True)
            subprocess.run([str(p / 'test')], check=True)


if __name__ == '__main__':
    unittest.main()
