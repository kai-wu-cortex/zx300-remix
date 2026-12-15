/* SPDX-License-Identifier: MIT. Shared by the launcher and ARM smoke test. */
#ifndef ZX300_RUST_LITE_POLICY_H
#define ZX300_RUST_LITE_POLICY_H
#include <stddef.h>
#include <stdint.h>

#define ZX_PRESSURE_LOW 1u
#define ZX_PRESSURE_UNKNOWN 32u
#define ZX_PRESSURE_BACKOFF 64u
#define ZX_PRESSURE_WRITE_BUSY 128u

uint32_t zx_rust_pressure(const unsigned char *data, size_t length, uint32_t previous);
/* Call after the common C playable reserve check. Zero admits a download.
 * Sizes are bytes, times are milliseconds. */
uint32_t zx_rust_prefetch(uint32_t pressure, uint32_t total, uint32_t received,
                          int32_t status, uint32_t elapsed, int32_t duration, uint32_t busy);
int32_t zx_rust_tempo(const float *ring, uint32_t count, uint32_t ticks);
/* Separate buffers, each 1..1024 bytes. Decode needs the exact original
 * length. A zero result means no encoding fits or an invalid block. */
size_t zx_catalog_lz4(const unsigned char *src, size_t len,
                      unsigned char *dst, size_t cap, uint32_t decode);
#endif
