/* SPDX-License-Identifier: MIT
 * Local clock policy shared by the state helper, UI status and HTTPS worker.
 * Never infer wall time from a peer, a build timestamp or an unauthenticated URL.
 */
#ifndef ZX300_NETWORK_TIME_H
#define ZX300_NETWORK_TIME_H
#include <time.h>
#include <stdint.h>
#define ZX_NETWORK_TIME_FLOOR 1767225600LL
#define ZX_NETWORK_TIME_LIMIT 2145916800LL
static inline int network_clock_ready(int64_t timestamp) {
    return timestamp >= ZX_NETWORK_TIME_FLOOR && timestamp < ZX_NETWORK_TIME_LIMIT;
}
static inline time_t network_clock_candidate(time_t now, time_t rtc, time_t last) {
    /* Respect a user correction, including one made after a fast RTC. */
    if (network_clock_ready(now)) return now;
    if (network_clock_ready(rtc)) return rtc;
    return network_clock_ready(last) ? last : 0;
}
static inline time_t network_parse_epoch(const char *text) {
    int64_t value = 0;
    for (int i = 0; i < 10; ++i) {
        if (text[i] < '0' || text[i] > '9') return 0;
        value = value * 10 + text[i] - '0';
    }
    if (text[10] && !(text[10] == '\n' && !text[11])) return 0;
    return network_clock_ready(value) ? (time_t)value : 0;
}
#endif
