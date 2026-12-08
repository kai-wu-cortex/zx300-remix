"""Exercise FLAC/24-bit container selection and container probing in player.c.

Mirrors the extraction style of test_zx300_pcm_rate.py: pull the real
production helpers out of player.c, compile them on the host, and assert on
behaviour. No device and no ALSA runtime are involved.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / 'tools/native-cloud/player.c'


def span(start_marker, end_marker):
    """Return the source between two markers, end marker excluded."""
    source = PLAYER.read_text()
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    return source[start:end]


# Pure helpers plus the container probe, lifted verbatim from player.c.
HELPERS = span('/* Largest rate the hardware renderer accepts.',
               'static uint64_t probe_audio_start')
PROBE = span('static uint64_t probe_audio_start', 'int main(')

PREAMBLE = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
'''

TEST_MAIN = r'''
static int write_all(const char *path,const unsigned char *data,size_t n){
 int fd=open(path,O_WRONLY|O_CREAT|O_TRUNC,0600);if(fd<0)return -1;
 ssize_t w=write(fd,data,n);close(fd);return w==(ssize_t)n?0:-1;
}
/* probe_audio_start() takes an fd; open, probe, close so no fd leaks. */
static uint64_t probe_path(const char *path,bool *flac){
 int fd=open(path,O_RDONLY);assert(fd>=0);
 uint64_t at=probe_audio_start(fd,flac);close(fd);return at;
}
int main(int argc,char **argv){
 assert(argc==2);
 char path[1024];snprintf(path,sizeof(path),"%s/probe.bin",argv[1]);
 bool flac=false;

 /* 16-bit and deeper sources map to the containers the renderer accepts. */
 assert(alsa_bits_for(16)==16);
 assert(alsa_bits_for(8)==16);
 assert(alsa_bits_for(17)==32);
 assert(alsa_bits_for(24)==32);
 assert(alsa_bits_for(32)==32);

 /* The rate window must admit real FLAC rates and still reject nonsense. */
 assert(MIN_RATE==8000);
 assert(MAX_RATE==192000);

 /* Bare FLAC stream: no ID3 tag, audio starts at byte 0. */
 const unsigned char bare[]={'f','L','a','C',0,0,0,34};
 assert(write_all(path,bare,sizeof(bare))==0);
 assert(probe_path(path,&flac)==0);
 assert(flac==true);

 /* MP3 with no tag. */
 const unsigned char mp3[]={0xff,0xfb,0x90,0x64,0,0,0,0};
 assert(write_all(path,mp3,sizeof(mp3))==0);
 assert(probe_path(path,&flac)==0);
 assert(flac==false);

 /* MP3 with a valid ID3v2 tag: audio starts after the 10-byte header plus the
  * 10-byte syncsafe body, i.e. byte 20. The fixture must carry the audio
  * bytes at that offset or the probe correctly reports "not a container". */
 const unsigned char id3[24]={'I','D','3',4,0,0,0,0,0,10,0,0,0,0,0,0,0,0,0,0,0xff,0xfb,0x90,0x64};
 assert(write_all(path,id3,sizeof(id3))==0);
 assert(probe_path(path,&flac)==20);
 assert(flac==false);

 /* FLAC behind an ID3v2 tag must still be recognised as FLAC. */
 const unsigned char id3flac[24]={'I','D','3',4,0,0,0,0,0,10,0,0,0,0,0,0,0,0,0,0,'f','L','a','C'};
 assert(write_all(path,id3flac,sizeof(id3flac))==0);
 assert(probe_path(path,&flac)==20);
 assert(flac==true);

 /* A syncsafe size with the high bit set is not valid ID3v2: reject it
  * rather than seeking to a bogus offset. */
 const unsigned char bad[24]={'I','D','3',4,0,0,0x80,0,0,10,0,0,0,0,0,0,0,0,0,0,0xff,0xfb,0x90,0x64};
 assert(write_all(path,bad,sizeof(bad))==0);
 assert(probe_path(path,&flac)==(uint64_t)-1);

 /* Truncated input must not be mistaken for a known container. */
 assert(write_all(path,bare,2)==0);
 assert(probe_path(path,&flac)==(uint64_t)-1);

 puts("ok");
 return 0;
}
'''


class ContainerMapping(unittest.TestCase):
    def test_bits_and_probe(self):
        code = PREAMBLE + HELPERS + PROBE + TEST_MAIN
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / 'test.c').write_text(code)
            subprocess.run(['cc', '-Wall', '-Wextra', '-Werror',
                            '-fsanitize=address,undefined',
                            str(p / 'test.c'), '-o', str(p / 'test')], check=True)
            out = subprocess.run([str(p / 'test'), str(p)], check=True,
                                 capture_output=True, text=True)
            self.assertEqual(out.stdout.strip(), 'ok')


if __name__ == '__main__':
    unittest.main()
