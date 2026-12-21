/* SPDX-License-Identifier: MIT. Limit dimensions before handing JPEG to Qt. */
#ifndef ZX300_APPLE_ARTWORK_H
#define ZX300_APPLE_ARTWORK_H
#include <stdbool.h>
#include <stddef.h>

#define AM_ART_MAX (96u * 1024u)

/* The filename alone is not a decode budget. Accept an 8-bit grayscale or
 * RGB baseline/progressive frame with a bounded SOF and complete scans. */
static bool am_jpeg(const unsigned char *b, size_t n) {
    if (!b || n < 4 || n > AM_ART_MAX || b[0] != 0xff || b[1] != 0xd8) return false;
    bool frame = false, scan = false;
    size_t p = 2;
    while (p < n) {
        if (b[p++] != 0xff) return false;
        while (p < n && b[p] == 0xff) p++;
        if (p == n) return false;
        unsigned tag = b[p++];
        if (tag == 0xd9) return scan && p == n;
        if (n - p < 2) return false;
        size_t len = 256u * b[p] + b[p + 1];
        if (len < 2 || len > n - p) return false;
        if (tag == 0xc0 || tag == 0xc2) {
            if (frame || len < 8 || b[p + 2] != 8) return false;
            unsigned h = 256u * b[p + 3] + b[p + 4], w = 256u * b[p + 5] + b[p + 6];
            unsigned channels = b[p + 7];
            if (!h || h > 160 || !w || w > 160 || (channels != 1 && channels != 3) ||
                len != 8 + 3 * channels) return false;
            frame = true;
        } else if (tag == 0xda) {
            if (!frame || len < 8 || len != 6u + 2u * b[p + 2]) return false;
            scan = true;
            p += len;
            size_t start = p;
            while (p + 1 < n) {
                if (b[p] != 0xff) p++;
                else if (!b[p + 1] || (b[p + 1] >= 0xd0 && b[p + 1] <= 0xd7)) p += 2;
                else break;
            }
            if (p == start) return false;
            continue;
        } else if (tag != 0xc4 && tag != 0xdb && tag != 0xdd && tag != 0xfe &&
                   (tag < 0xe0 || tag > 0xef)) {
            /* In particular, do not permit a later DNL to redefine height. */
            return false;
        }
        p += len;
    }
    return false;
}
#endif
