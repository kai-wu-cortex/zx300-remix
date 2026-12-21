/* SPDX-License-Identifier: MIT. Synthetic samples only, independent of /proc. */
#define ZX300_RUST_LITE 1
#include "policy.h"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdio.h>

static const unsigned char low[] =
    "MemFree: 18276 kB\nCached: 86596 kB\nInactive(file): 3372 kB\n"
    "Shmem: 216 kB\nDirty: 304 kB\nWriteback: 0 kB\n"
    "SwapTotal: 0 kB\nSwapFree: 0 kB\n";

int main(void) {
    struct zx_swap_watch watch = {0};
    uint32_t flags = ZX_PRESSURE_UNKNOWN, delay = 0;
    uint64_t last_trim = 0;
    for (unsigned i = 1; i <= 40; ++i) {
        uint64_t now = i * 2000u;
        struct zx_memory_sample m = zx_memory_sample(
            low, sizeof low - 1, flags, delay, last_trim ? now - last_trim : UINT64_MAX);
        assert(m.flags == (ZX_PRESSURE_LOW | ZX_PRESSURE_BACKOFF));
        assert(m.thumbnail_ms == UINT32_MAX);
        assert(m.trim_heap == (i == 2 || i == 17 || i == 32));
        if (m.trim_heap) last_trim = now;
        /* Pretend the allocator ran. Never activate a swap backend. */
        assert(zx_swap_after_trim(&watch, low, sizeof low - 1, now, m.trim_heap) == (i == 6));
        flags = m.flags;
        delay = m.thumbnail_ms;
    }
    assert(watch.requested == 1);
    assert(!zx_swap_after_trim(&watch, NULL, 0, 82000, 0));
    assert(watch.requested == 1);
    puts("PRESSURE_ABI_OK");
    return 0;
}
