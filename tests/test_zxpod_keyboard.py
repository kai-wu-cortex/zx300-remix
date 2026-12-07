"""Exercise the production key geometry/editor with Unicode and full buffers."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'sources/astrapod/apps-ipod'

class KeyboardTests(unittest.TestCase):
    def test_keyboard(self):
        source = (ROOT / 'ui/zxpod_keyboard.h').read_text()
        # The model is shared with the renderer; isolate only the LCD-free part.
        model = source[source.index('enum { ZXKEY'):source.index('static inline void zxpod_keyboard_draw')]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'draw').mkdir()
            (p / 'draw/screen_access.h').write_text('struct screen;\n')
            (p / 'rbunicode.h').write_text('typedef unsigned int ucschar_t;\n')
            (p / 'probe.c').write_text('''
#include <assert.h>
#include <string.h>
#include "widgets/edit_line.h"
''' + model + '''
int main(void) {
    for (int n=0;n<2;n++) for (int u=0;u<2;u++)
        for (int y=-1;y<=800;y++) for (int x=-1;x<=480;x++) {
            int k=zxpod_key(x,y,n,u);
            if(x<0||x>=480||y<496||y>=800) assert(k==ZXKEY_NONE);
            else assert(k==0||(k>=32&&k<=126)||(k>=ZXKEY_BACK&&k<=ZXKEY_LANGUAGE));
        }
    assert(zxpod_key(24,530,0,0)=='q');
    assert(zxpod_key(24,530,0,1)=='Q');
    assert(zxpod_key(24,530,1,0)=='1');
    assert(zxpod_key(440,680,0,0)==ZXKEY_BACK);
    assert(zxpod_key(440,770,0,0)==ZXKEY_DONE);
    struct edit_line e={.text={0x97f3,0x4e50},.len=2,.caret=1,.max_len=4};
    assert(zxpod_type(&e,'A'));
    assert(e.len==3&&e.caret==2&&e.text[0]==0x97f3&&e.text[1]=='A'&&e.text[2]==0x4e50);
    assert(zxpod_type(&e,ZXKEY_BACK));
    assert(e.len==2&&e.caret==1&&e.text[1]==0x4e50);
    e.caret=0;assert(!zxpod_type(&e,ZXKEY_BACK));
    assert(!zxpod_type(&e,ZXKEY_DONE));
    e.max_len=2;assert(!zxpod_type(&e,'B'));
    e=(struct edit_line){.max_len=EDIT_LINE_MAX+10};
    for(int i=0;i<EDIT_LINE_MAX;i++) assert(zxpod_type(&e,'x'));
    assert(!zxpod_type(&e,'x'));
    for(int i=0;i<EDIT_LINE_MAX;i++) assert(zxpod_type(&e,ZXKEY_BACK));
    assert(!zxpod_type(&e,ZXKEY_BACK));
    struct zxpod_ime ime={.chinese=true};
    e=(struct edit_line){.max_len=4};
    assert(zxpod_ime_key(&ime,&e,'y')==1);
    assert(zxpod_ime_key(&ime,&e,'e')==1);
    const char *c=zxpod_candidates(&ime);assert(strstr(c,"夜"));
    int slot=(strstr(c,"夜")-c)/3;ime.page=slot/5;
    assert(zxpod_ime_key(&ime,&e,512+slot%5)==2);
    assert(e.text[0]==0x591c && e.len==1 && !ime.composing[0]);
    assert(zxpod_ime_key(&ime,&e,ZXKEY_DONE)==3);
    strcpy(ime.composing,"shi");
    assert(zxpod_ime_tap(&ime,&e,440,450)==1 && ime.page==1);
    assert(zxpod_ime_tap(&ime,&e,20,450)==1 && ime.page==0);
    e.max_len=1;assert(zxpod_ime_key(&ime,&e,512)==1);
    assert(!strcmp(ime.composing,"shi") && e.len==1);
    assert(zxpod_ime_key(&ime,&e,ZXKEY_BACK)==1 && !strcmp(ime.composing,"sh"));
    strcpy(ime.composing,"zzzz");assert(!*zxpod_candidates(&ime));
    for(unsigned i=1;i<sizeof(zxpod_pinyin_table)/sizeof(zxpod_pinyin_table[0]);i++)
        assert(strcmp(zxpod_pinyin_table[i-1].key,zxpod_pinyin_table[i].key)<0);
    return 0;
}
''')
            subprocess.run(['cc','-std=c99','-fsanitize=address,undefined','-I',str(p),'-I',str(ROOT),'-I',str(ROOT/'ui'),str(p/'probe.c'),'-o',str(p/'probe')],check=True)
            subprocess.run([str(p/'probe')],check=True)

if __name__ == '__main__':
    unittest.main()
