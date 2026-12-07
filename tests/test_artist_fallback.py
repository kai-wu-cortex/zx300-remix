"""Exercise the real artist fallback selection against cached/uncached albums."""
from pathlib import Path
import subprocess, tempfile, unittest
ROOT=Path(__file__).resolve().parents[1]
class ArtistFallbackTests(unittest.TestCase):
    def test_selection(self):
        text=(ROOT/'sources/astrapod/apps-ipod/screens/covers/artist_portraits.c').read_text()
        fn=text[text.index('static unsigned int artist_fallback_art_key'):]
        fn=fn[:fn.index('\n#endif')]
        harness=r'''
#include <assert.h>
#include <stdbool.h>
#define MAX_PATH 256
struct tagcache_album {long artist_seek; unsigned art_hash; int year,tracks,spoken;};
static struct {struct {long seek;} artist_index[2];} carousel_idx={{{7},{9}}};
static struct tagcache_album albums[]={{7,10,2000,10,0},{7,11,2010,10,0},{7,12,2020,10,10},{7,13,2025,10,0},{9,14,2026,10,0}};
static int cached[15];
static int tagcache_album_count(void){return 5;}
static bool tagcache_album_get(int i,struct tagcache_album *a){*a=albums[i];return true;}
static int art_cache_size_index(const char *s){(void)s;return 3;}
static bool art_cache_lookup_hash(unsigned hash,int size,char *out,int len,bool *placeholder){
 (void)size;(void)out;(void)len;*placeholder=!cached[hash];return true;
}
FUNCTION
int main(void){
 assert(artist_fallback_art_key(0)==0);
 cached[12]=1;assert(artist_fallback_art_key(0)==12);
 cached[10]=1;assert(artist_fallback_art_key(0)==10);
 cached[11]=1;assert(artist_fallback_art_key(0)==11);
 cached[14]=1;assert(artist_fallback_art_key(0)==11);
 assert(artist_fallback_art_key(1)==14);
 cached[13]=1;assert(artist_fallback_art_key(0)==13);
 return 0;
}
'''.replace('FUNCTION',fn)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'test.c').write_text(harness)
            subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)
