"""ZX300 theme defaults and exhaustive touch hit bounds, real C under sanitizers."""
import subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'sources/astrapod/apps-ipod'
class ZxpodTests(unittest.TestCase):
 def test_theme_and_touch(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);(p/'draw').mkdir()
   (p/'config.h').write_text('#define SONY_NWZX300 1\n#define LCD_WIDTH 480\n#define LCD_HEIGHT 800\n')
   (p/'lcd.h').write_text('''#define LCD_RGBPACK(r,g,b) ((((r)&248)<<8)|(((g)&252)<<3)|((b)>>3))
#define RGB_UNPACK_RED(x) (((x)>>8)&248)
#define RGB_UNPACK_GREEN(x) (((x)>>3)&252)
#define RGB_UNPACK_BLUE(x) (((x)<<3)&248)
''')
   (p/'draw/color.h').write_text('unsigned color_contrast(unsigned,unsigned); unsigned color_tone_bound(unsigned,int,int);\n')
   (p/'test.c').write_text(r'''
#include <assert.h>
#include <string.h>
#include "ui/native_theme.h"
#include "ui/animation.h"
uint32_t ui_frame_period_q8(void){return (1000000u<<8)/60u;}
static void visible_motion(const struct ui_theme *theme){
 for(int pop=0;pop<2;pop++){
  struct ui_tween t={.from=pop?0:480,.to=pop?480:0,.frames=theme->motion[pop?UI_MOTION_POP:UI_MOTION_PUSH],.easing=theme->easing};
  int previous=ui_tween_sample(&t,0);
  for(unsigned i=1;i<=t.frames;i++){
   int current=ui_tween_sample(&t,i);
   assert(pop?current>previous:current<previous);
   previous=current;
  }
  assert(previous==t.to);
 }
}
#include "ui/zxpod_layout.h"
#include "ui/nano_layout.h"
#include "ui/zxpod_home_layout.h"
/* Palette math is outside this probe; these must never be reached. */
unsigned color_contrast(unsigned a,unsigned b){(void)a;(void)b;assert(0);return 0;}
unsigned color_tone_bound(unsigned a,int b,int c){(void)a;(void)b;(void)c;assert(0);return 0;}
int main(void){
 assert(zxpod_home_search_hit(24,124));assert(zxpod_home_search_hit(455,179));
 assert(!zxpod_home_search_hit(23,124));assert(!zxpod_home_search_hit(456,150));
 assert(!zxpod_home_search_hit(200,123));assert(!zxpod_home_search_hit(200,180));
 assert(!zxpod_home_search_hit(420,208));assert(!zxpod_home_search_hit(420,760));
 assert((ZXPOD_HOME_PLAYER_Y-ZXPOD_HOME_ROWS_Y)/72==7);
 struct ui_theme classic,zx,again,nano;
 ui_theme_builtin(&nano,UI_THEME_NANO7);
 assert(!strcmp(ui_theme_builtin_name(UI_THEME_NANO7),"nano7"));
 assert(nano.style[UI_STYLE_PRESENTATION]==UI_PRESENTATION_NANO7);
 assert(nano.color[UI_COLOR_ACCENT]==0x168bdb);
 assert(nano.metric[UI_METRIC_ROW_HEIGHT]>=64);
 assert(nano.gradient[UI_GRADIENT_STATUS].nrows==27);
 assert(nano.color[UI_COLOR_WPS_BG]==0x191919);
 assert(nano_player_hit(240,NANO_SEEK_Y)==ZXPOD_HIT_SEEK);
 assert(nano_player_hit(240,ZXPOD_SEEK_Y)==ZXPOD_HIT_NONE);
 assert(nano_player_hit(432,470)==ZXPOD_HIT_NONE);
 assert(nano_player_hit(240,644)==ZXPOD_HIT_PLAY);
 for(int y=-1;y<=800;y++)for(int x=-1;x<=480;x++) {
  enum zxpod_hit h=nano_player_hit(x,y);
  if(x<0||x>=480||y<0||y>=800)assert(h==ZXPOD_HIT_NONE);
  if(h==ZXPOD_HIT_SEEK)assert(x>=32&&x<=448&&y>=160&&y<240);
 }

 assert(!strcmp(nano.font[UI_FONT_LIST],"26-noto-sans-medium"));
 ui_theme_builtin(&classic,UI_THEME_CLASSIC);
 ui_theme_builtin(&zx,UI_THEME_ZXPOD);
 ui_theme_builtin(&again,UI_THEME_CLASSIC);
 assert(!memcmp(&classic,&again,sizeof(classic)));
 assert(!strcmp(ui_theme_builtin_name(UI_THEME_ZXPOD),"zxpod"));
 visible_motion(&zx);visible_motion(&nano);
 assert(zx.metric[UI_METRIC_ROW_HEIGHT]==72);
 assert(zx.metric[UI_METRIC_LIST_ART_ROW_HEIGHT]==96);
 assert(zx.metric[UI_METRIC_STATUS_HEIGHT]==64);
 assert(zx.color[UI_COLOR_ACCENT]==0xe92b49);
 assert(zx.color[UI_COLOR_BACKGROUND]==0xffffff);
 assert(zx.color[UI_COLOR_SELECTED_TEXT]==0x171719);
 assert(zx.style[UI_STYLE_WPS_LAYOUT]==UI_WPS_LAYOUT_CLASSIC);
 assert(zx.style[UI_STYLE_PRESENTATION]==UI_PRESENTATION_ZXPOD);
 assert(classic.style[UI_STYLE_PRESENTATION]==UI_PRESENTATION_LEGACY);
 assert(zx.gradient[UI_GRADIENT_SELECTION].stops==0);
 assert(!strcmp(zx.font[UI_FONT_LIST],"26-noto-sans-medium"));
 assert(!strcmp(zx.font[UI_FONT_LYRICS_FOCUS],"26-noto-sans-medium"));
 assert(zxpod_player_hit(240,644)==ZXPOD_HIT_PLAY);
 assert(zxpod_player_hit(120,644)==ZXPOD_HIT_PREVIOUS);
 assert(zxpod_player_hit(360,644)==ZXPOD_HIT_NEXT);
 assert(zxpod_player_hit(100,768)==ZXPOD_HIT_QUEUE);
 assert(zxpod_player_hit(360,768)==ZXPOD_HIT_LYRICS);
 assert(zxpod_player_hit(240,320)==ZXPOD_HIT_NONE);
 for(int y=-1;y<=800;y++)for(int x=-1;x<=480;x++){
  enum zxpod_hit h=zxpod_player_hit(x,y);
  if(x<0||x>=480||y<0||y>=800) assert(h==ZXPOD_HIT_NONE);
  if(h==ZXPOD_HIT_SEEK)assert(x>=32&&x<=448&&y>=528&&y<592);
  if(h==ZXPOD_HIT_VOLUME)assert(x>=56&&x<=424&&y>=680&&y<736);
 }
 return 0;
}
''')
   subprocess.run(['cc','-std=c99','-fsanitize=address,undefined','-I',str(p),'-I',str(SRC),str(SRC/'ui/native_theme.c'),str(SRC/'ui/animation.c'),str(p/'test.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)
if __name__=='__main__':unittest.main()

