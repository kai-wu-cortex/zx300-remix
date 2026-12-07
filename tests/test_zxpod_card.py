"""Production Cover Flow sheet geometry must fit its texture and hit region."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'sources/astrapod/apps-ipod'
class CardTests(unittest.TestCase):
    def test_card_bounds(self):
        source=(ROOT/'screens/covers/carousel.c').read_text()
        definitions=source[source.index('#define ALBUM_PANEL_WIDTH'):source.index('struct panel_track {')]
        paint=source[source.index('    if(selected && ui_theme_zxpod())'):]
        paint=paint[:paint.index('    bool ready = row->index')]

        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            code='''
#include <assert.h>
#include <stdbool.h>
#define SONY_NWZX300 1
#define LCD_WIDTH 480
#define LCD_HEIGHT 800
#define ALBUM_BLUR_PANEL_W 440
#define ALBUM_BLUR_PANEL_H 728
#define ALBUM_BLUR_DIVIDER 84
#define ALBUM_BLUR_ROWS_TOP 84
#define ALBUM_BLUR_ROW_PITCH 40
#define ALBUM_BLUR_TEXT_LEFT 16
#define ALBUM_BLUR_HEADER_RIGHT 428
#define ALBUM_BLUR_ROWS_RIGHT 428
#define ALBUM_BLUR_ROWS 16
#define MAX(a,b) ((a)>(b)?(a):(b))
#define MIN(a,b) ((a)<(b)?(a):(b))
static bool active;
static bool ui_theme_zxpod(void){return active;}
static struct {int zxpod_row_height;} global_settings;
'''+definitions+'''
#define ARRAYLEN(a) (sizeof(a)/sizeof((a)[0]))
static unsigned short panel_bar[40];
static int painted;
static bool stock_look(void){return true;}
static void lcd_set_foreground(unsigned c){(void)c;}
static void lcd_hline(int x,int end,int y){(void)x;(void)end;(void)y;painted++;}
static void lcd_fillrect(int x,int y,int w,int h){(void)x;(void)y;(void)w;painted+=h;}
struct panel_ink {unsigned selection;};
static void panel_mark(int y,const struct panel_ink *ink){(void)y;(void)ink;}
static void paint_selected(void) {
    const struct panel_ink storage={1},*ink=&storage;
    struct {int width;} area={440},*rows=&area;
    int y=0;bool selected=true;
'''+paint+'''
}
int main(void) {
    int slots[PANEL_MAX_ROWS]; (void)slots;
    for(int theme=0;theme<2;theme++)for(int pitch=0;pitch<=128;pitch++) {
        active=theme;global_settings.zxpod_row_height=pitch;
        painted=0;paint_selected();assert(painted==PANEL_PITCH);
        assert(ALBUM_PANEL_X==20);
        assert(ALBUM_PANEL_Y+ALBUM_PANEL_HEIGHT==800);
        assert(ALBUM_PANEL_X+ALBUM_PANEL_WIDTH<=480);
        assert(ALBUM_PANEL_ROWS<=PANEL_MAX_ROWS);
        assert(PANEL_ROWS_Y+ALBUM_PANEL_ROWS*PANEL_PITCH<=ALBUM_PANEL_HEIGHT);
        assert(PANEL_TEXTURE_H==ALBUM_PANEL_HEIGHT);
        assert(PANEL_TEXTURE_W==ALBUM_PANEL_WIDTH);
        if(theme) {
            assert(ALBUM_PANEL_Y==320);
            assert(PANEL_PITCH>=64&&PANEL_PITCH<=80);
            assert(ALBUM_PANEL_ROWS>=4&&ALBUM_PANEL_ROWS<=6);
        } else {assert(ALBUM_PANEL_Y==72);assert(PANEL_PITCH==40);}
    }
    return 0;
}
'''
            (p/'test.c').write_text(code)
            subprocess.run(['cc','-std=c99','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)
if __name__=='__main__': unittest.main()
