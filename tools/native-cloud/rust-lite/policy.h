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
struct zx_memory_sample { uint32_t flags, thumbnail_ms, trim_heap; };
/* Pass UINT64_MAX before the first attempt. trim_heap is local to launcher. */
struct zx_memory_sample zx_memory_sample(const unsigned char *data, size_t length,
                                         uint32_t previous, uint32_t prior_delay,
                                         uint64_t since_trim_ms);
#include "../var_swap_config.h"
#if ZX300_VAR_SWAP
/* Zero-initialize once. Only the event loop updates this state. No system
 * calls are made here. A request is not permission to use a given backend. */
struct zx_swap_watch { uint64_t last_ms, armed_ms; uint32_t requested; };
uint32_t zx_swap_after_trim(struct zx_swap_watch *watch, const unsigned char *data,
                            size_t length, uint64_t now_ms, uint32_t trimmed_this_sample);
#endif
#ifdef __linux__
struct zx_sony_history {
    uint64_t time, trigger, pointer;
    uint32_t tid, group, rate, bits;
};
uint32_t zx_sony_pcm(struct zx_sony_history *history, uint64_t time_ms, uint32_t idle);
int32_t zx_sony_window(const uint8_t *map,size_t n,uint32_t total,uint32_t prefix,
                       uint64_t pos,uint32_t count,uint32_t *missing);
#endif
uint32_t zx_thumbnail_delay_ms(const unsigned char *data, size_t length, uint32_t prior);
struct zx_library_fields { const char *id, *name, *artist, *level, *format; int32_t duration; uint32_t art; };
size_t zx_library_row(const struct zx_library_fields *fields, unsigned char *dst, size_t cap);
size_t zx_spectrum_array(char *out, size_t capacity, const int32_t *values, size_t count);
int32_t zx_stream_parse(const unsigned char *data, size_t length, uint32_t *received, uint32_t *total);
uint32_t zx_stream_poll_ms(uint32_t received, uint32_t total, uint32_t elapsed_ms, int32_t duration_ms);
struct zx_pulse {
    const char *phase, *cache_phase, *song_id, *ticket;
    uint32_t flags, elapsed, volume, received, total, index, absolute, tracks, buffered, size;
};
size_t zx_status_rows(const struct zx_pulse *p, char *out, size_t cap);
uint32_t zx_status_cursor(const char *src, size_t len, uint32_t dst[3]);
size_t zx_lyric_index(const char *src, size_t len, char *out, size_t cap);
struct zx_quality_key {
    uint64_t at;
    uint32_t play, queue;
    unsigned char path[512];
};
uint32_t zx_quality_reuse(struct zx_quality_key *key, uint64_t now, uint32_t play, uint32_t queue,
                          const char *path, size_t length);
/* Failed attempts include fork failures. Zero ends automatic artwork retries. */
uint32_t zx_cover_retry_ms(uint32_t attempts, uint32_t spawn_failure);
struct zx_cover_budget { uint32_t level, radius, row_px, player_px, spacing_ms; };
struct zx_cover_budget zx_cover_budget(int32_t available_kib, uint32_t rss_kib, uint32_t previous);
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
