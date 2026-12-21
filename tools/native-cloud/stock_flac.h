/* SPDX-License-Identifier: MIT. Matches rust-lite/stock_flac.rs */
#ifndef ZX_STOCK_FLAC_H
#define ZX_STOCK_FLAC_H
#include <stddef.h>
#include <stdint.h>
struct zx_sf_info {
 uint64_t totalPCMFrameCount,firstFLACFramePosInBytes;
 uint32_t sampleRate,channels,bitsPerSample;
};
extern void *zx_sf_open(void*,uint64_t,size_t(*)(void*,uint64_t,void*,size_t),struct zx_sf_info*);
extern int zx_sf_read(void*,int32_t*,unsigned);
extern int zx_sf_seek(void*,uint64_t);
extern void zx_sf_close(void*);
#endif
