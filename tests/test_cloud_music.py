"""Exercise the production LRC/result readers with real UTF-8 and bad rows."""
import subprocess, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class CloudReaders(unittest.TestCase):
 def test_readers(self):
  source=(ROOT/'sources/astrapod/apps-ipod/screens/cloud_music.c').read_text()
  readers=source[source.index('static void load_results('):source.index('static void load_art(')]
  with tempfile.TemporaryDirectory() as td:
   d=Path(td)
   (d/'cloud-result').write_text('1393048282\t52730\tAunt Tagonist\tKevin MacLeod\ninvalid\t1\tbad\tbad\n123\t200000\t夜航\t林间回声\n',encoding='utf-8')
   (d/'123.lrc').write_text('[ti:夜航]\n[00:02.34][00:03.456]林间回声\n[00:01.1]微光\n[00:62.00]invalid\n[offset:-200]\n[00:00.10]开始\n',encoding='utf-8')
   prefix=r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#define MAX_PATH 1024
#define LIMIT 20
#define MAX(a,b) ((a)>(b)?(a):(b))
struct song {char id[24],name[256],artist[256];int duration;};
struct lyric {long ms;char text[256];};
static struct song songs[LIMIT],playing;
static struct lyric lyrics[256];
enum { SEARCH,ACCOUNT };
static int page;
static int count,top,selected,lyric_count,lyric_scroll;
static bool follow_lyrics;
static char notice[160];
static int read_line(int fd,char *out,int size){int n=0;char c;while(read(fd,&c,1)==1){if(n<size-1)out[n++]=c;if(c=='\n')break;}out[n]=0;return n;}
"""
   readers=readers.replace('/CloudMusic/',td+'/')
   main=r"""
int main(void){load_results();assert(count==2);assert(!strcmp(songs[1].name,"夜航"));assert(songs[0].duration==52730);
strcpy(playing.id,"123");load_lyrics();assert(lyric_count==4);assert(lyrics[0].ms==0);assert(lyrics[1].ms==900);assert(lyrics[2].ms==2140);assert(lyrics[3].ms==3256);assert(!strcmp(lyrics[2].text,"林间回声"));assert(follow_lyrics);return 0;}
"""
   c=d/'test.c';c.write_text(prefix+'\n#define ROCKBOX_DIR "'+td+'"\n'+readers+main)
   subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(c),'-o',str(d/'test')],check=True)
   subprocess.run([str(d/'test')],check=True)
if __name__=='__main__':unittest.main()
