/* SPDX-License-Identifier: MIT. Private wire format shared by the two ARM binaries. */
#ifndef ZX_ANALYZER_PACKET_H
#define ZX_ANALYZER_PACKET_H
#include <stdint.h>
#include <stddef.h>
enum { AZ_BLOCK=1152 };
struct az_packet {
    uint64_t sent_ms;
    uint32_t seq,epoch,rate,bits,channels,frames,flac,kbps,drops;
    int32_t data[2*AZ_BLOCK];
};
#endif
