"""Decode real FLAC streams through the callbacks player.c installs.

Builds minimal but valid native FLAC streams (STREAMINFO plus one verbatim
frame) and decodes them with the vendored dr_flac using the same clamped
read/seek/tell callbacks player.c uses. Covers 16-bit/44.1 kHz and
24-bit/96 kHz, which is what selects the S16_LE versus S32_LE container.

No device, no ALSA runtime: dr_flac is header-only and the callbacks are
plain pread wrappers.
"""
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / 'tools/native-cloud/vendor'


def crc8(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def crc16(data):
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x8005) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def flac_verbatim(rate, channels, bits, samples):
    """One fixed-block-size frame of verbatim (uncompressed) subframes."""
    block = len(samples)
    out = bytearray(b'fLaC')
    out += bytes([0x80, 0x00, 0x00, 0x22])       # last metadata block, STREAMINFO, 34 bytes
    out += struct.pack('>HH', block, block)     # min/max block size
    out += b'\x00' * 6                           # min/max frame size unknown
    out += ((rate << 44) | ((channels - 1) << 41) |
            ((bits - 1) << 36) | block).to_bytes(8, 'big')
    out += b'\x00' * 16                          # MD5 unset

    hdr = bytearray(b'\xff\xf8')                 # sync, fixed block size
    # block size code 7 -> 16-bit (blocksize-1) follows; rate code 0 -> STREAMINFO
    hdr.append((0x07 << 4) | 0x00)
    # channel assignment 1 -> two independent channels; sample size from STREAMINFO
    hdr.append((1 << 4) | (0x00 << 1))
    hdr.append(0x00)                             # coded frame number 0
    hdr += struct.pack('>H', block - 1)
    hdr.append(crc8(bytes(hdr)))

    frame = bytearray(hdr)
    for _ in range(channels):
        frame.append(0x02)                       # SUBFRAME_VERBATIM
        for s in samples:
            if bits == 16:
                frame += struct.pack('>h', s)
            elif bits == 24:
                frame += struct.pack('>i', s)[1:]  # low 3 bytes = 24-bit two's complement
            else:
                raise ValueError('unsupported test depth')
    frame += struct.pack('>H', crc16(bytes(frame)))
    out += frame
    return bytes(out)


# The frame header carries rate code 0, so dr_flac takes both the rate and the
# sample depth from STREAMINFO and the two cases differ only in that block.
HARNESS = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>

#define DR_FLAC_IMPLEMENTATION
#define DR_FLAC_NO_STDIO
#define DR_FLAC_NO_OGG
#include "dr_flac.h"

/* Identical to the streaming callbacks in player.c, including the clamp to
 * the bytes the downloader has already written. */
struct flac_io {int fd;const unsigned long *received;uint64_t pos;};
static size_t flac_on_read(void *user,void *out,size_t bytes){
 struct flac_io *io=user;
 uint64_t limit=*io->received;
 if(io->pos>=limit)return 0;
 uint64_t room=limit-io->pos;
 if(bytes>room)bytes=(size_t)room;
 ssize_t n=pread(io->fd,out,bytes,(off_t)io->pos);
 if(n<=0)return 0;
 io->pos+=(uint64_t)n;return (size_t)n;
}
static drflac_bool32 flac_on_seek(void *user,int offset,drflac_seek_origin origin){
 struct flac_io *io=user;
 int64_t base=origin==DRFLAC_SEEK_SET?0:(origin==DRFLAC_SEEK_CUR?(int64_t)io->pos:-1);
 if(base<0)return DRFLAC_FALSE;
 int64_t target=base+offset;
 if(target<0)return DRFLAC_FALSE;
 io->pos=(uint64_t)target;return DRFLAC_TRUE;
}
static drflac_bool32 flac_on_tell(void *user,drflac_int64 *cursor){
 struct flac_io *io=user;*cursor=(drflac_int64)io->pos;return DRFLAC_TRUE;
}

int main(int argc,char **argv){
 assert(argc==5);
 const char *path=argv[1];
 unsigned expect_frames=(unsigned)strtoul(argv[2],NULL,10);
 unsigned expect_rate=(unsigned)strtoul(argv[3],NULL,10);
 unsigned expect_bits=(unsigned)strtoul(argv[4],NULL,10);

 unsigned long received=1u<<20;      /* whole file already downloaded */
 struct flac_io io={-1,&received,0};
 io.fd=open(path,O_RDONLY);assert(io.fd>=0);

 drflac *f=drflac_open(flac_on_read,flac_on_seek,flac_on_tell,&io,NULL);
 assert(f!=NULL);
 assert(f->sampleRate==expect_rate);
 assert(f->channels==2);
 assert(f->bitsPerSample==expect_bits);

 drflac_int32 pcm[1152*2];
 drflac_uint64 got=drflac_read_pcm_frames_s32(f,1152,pcm);
 assert(got==expect_frames);

 /* dr_flac left-justifies into 32 bits, so the sample occupies the top
  * bits_per_sample bits. Values must round-trip exactly. */
 int shift=(int)(32-expect_bits);
 assert((pcm[0]>>shift)==1000);
 assert((pcm[1]>>shift)==1000);
 assert((pcm[2]>>shift)==-1000);
 assert((pcm[3]>>shift)==-1000);

 drflac_close(f);close(io.fd);
 puts("ok");
 return 0;
}
'''

SAMPLES = [1000, -1000, 2000, -2000]


class FlacDecode(unittest.TestCase):
    def _run(self, rate, bits):
        data = flac_verbatim(rate, 2, bits, SAMPLES)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / 'a.flac').write_bytes(data)
            (p / 't.c').write_text(HARNESS)
            subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-I', str(VENDOR),
                            str(p / 't.c'), '-o', str(p / 't')], check=True)
            out = subprocess.run([str(p / 't'), str(p / 'a.flac'),
                                  str(len(SAMPLES)), str(rate), str(bits)],
                                 check=True, capture_output=True, text=True)
            self.assertEqual(out.stdout.strip(), 'ok')

    def test_16bit_44100(self):
        self._run(44100, 16)

    def test_24bit_96000(self):
        self._run(96000, 24)


if __name__ == '__main__':
    unittest.main()
