/* SPDX-License-Identifier: MIT. Single owner in the launcher event loop. */
#include "policy.h"

/* Unknown blocks work but does not establish that memory was low. Applying
 * the recovery threshold before the first read can suppress work forever
 * on devices whose normal free memory stays within the hysteresis band. */
static uint32_t rust_mem_state = ZX_PRESSURE_UNKNOWN;
static uint32_t rust_thumb_delay;
static uint64_t rust_mem_at;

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
    rust_mem_state = zx_rust_pressure(data, n > 0 ? (size_t)n : 0, prev);
    if (!(rust_mem_state & ZX_PRESSURE_UNKNOWN))
        rust_thumb_delay = zx_thumbnail_delay_ms(data, (size_t)n, rust_thumb_delay);
    rust_mem_at = tick;
    if (prev != rust_mem_state)
        fprintf(stderr, "RUST_LITE_PRESSURE old=%u new=%u\n", prev, rust_mem_state);
    return rust_mem_state;
}
