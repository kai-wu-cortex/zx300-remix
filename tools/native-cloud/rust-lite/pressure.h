/* SPDX-License-Identifier: MIT. Single owner in the launcher event loop. */
#include "policy.h"
#if defined(__linux__) && defined(__GLIBC__)
#include <malloc.h>
#endif

/* Unknown blocks work but does not establish that memory was low. Applying
 * the recovery threshold before the first read can suppress work forever
 * on devices whose normal free memory stays within the hysteresis band. */
static uint32_t rust_mem_state = ZX_PRESSURE_UNKNOWN;
static uint32_t rust_thumb_delay;
static uint64_t rust_mem_at;
static uint64_t rust_trim_at;

#if ZX300_VAR_SWAP
#include <stdbool.h>
static struct zx_swap_watch rust_swap_watch;
static bool rust_swap_pending;
static inline bool rust_take_swap_request(void) {
    bool pending = rust_swap_pending;
    rust_swap_pending = false;
    return pending && now() - rust_mem_at < 2000;
}
#endif

static uint32_t rust_pressure_sample(void) {
    uint64_t tick = now();
    if (rust_mem_at && tick - rust_mem_at < 2000) return rust_mem_state;

    unsigned char data[4096];
    int fd = open("/proc/meminfo", O_RDONLY | O_CLOEXEC);
    ssize_t n = -1;
    if (fd >= 0) {
        do { n = read(fd, data, sizeof(data)); } while (n < 0 && errno == EINTR);
        close(fd);
    }
    uint32_t prev = rust_mem_state;
    struct zx_memory_sample sample = zx_memory_sample(
        data, n > 0 ? (size_t)n : 0, prev, rust_thumb_delay,
        rust_trim_at ? tick - rust_trim_at : UINT64_MAX);
    rust_mem_state = sample.flags;
    rust_thumb_delay = sample.thumbnail_ms;
    rust_mem_at = tick;
#if defined(__linux__) && defined(__GLIBC__)
    if (sample.trim_heap) {
        /* glibc releases unused chunks only. Leave 64 KiB at the top
         * for subsequent status requests. Rate-limit failed attempts too. */
        rust_trim_at = tick;
        int released = malloc_trim(64u * 1024u);
        fprintf(stderr, "RUST_LITE_TRIM released=%d\n", released);
    }
#endif
#if ZX300_VAR_SWAP
    rust_swap_pending = zx_swap_after_trim(&rust_swap_watch, data,
        n > 0 ? (size_t)n : 0, tick, rust_trim_at && rust_trim_at == tick) != 0;
#endif
    if (prev != rust_mem_state)
        fprintf(stderr, "RUST_LITE_PRESSURE old=%u new=%u\n", prev, rust_mem_state);
    return rust_mem_state;
}
