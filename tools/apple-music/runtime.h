/* SPDX-License-Identifier: MIT
 * Metadata-only probe for the on-device Apple Music diagnostics page.
 * Never load libraries, start a browser, open a token or query an account.
 */
#pragma once
#include <stdbool.h>
#include <stdio.h>
#include <sys/stat.h>

#ifndef APPLE_RUNTIME_FILE
static bool apple_runtime_file(const char *path) {
    struct stat st;
    return !stat(path, &st) && S_ISREG(st.st_mode) && st.st_size > 0;
}
#define APPLE_RUNTIME_FILE apple_runtime_file
#endif

/* Fixed paths only. A library name says nothing about ABI compatibility,
 * codecs, protected media, user authorization or working audio output. */
static bool apple_candidate(const char *const names[]) {
    static const char *const dirs[] = {
        "/system/lib/", "/usr/lib/", "/usr/lib/arm-linux-gnueabihf/",
        "/system/vendor/rockbox-zx300/apple-music/lib/"
    };
    char path[128];
    for (size_t d = 0; d < sizeof(dirs)/sizeof(*dirs); d++) {
        for (size_t i = 0; names[i]; i++) {
            int n = snprintf(path, sizeof(path), "%s%s", dirs[d], names[i]);
            if (n > 0 && (size_t)n < sizeof(path) && APPLE_RUNTIME_FILE(path)) return true;
        }
    }
    return false;
}

static int apple_runtime_report(char *out, size_t size, bool token_present) {
    static const char *const webkit[] = {
        "libWPEWebKit-2.0.so.1", "libWPEWebKit-2.0.so", "libWPEWebKit-1.1.so.0",
        "libWPEWebKit-1.1.so", "libWPEWebKit-1.0.so.0", NULL
    };
    static const char *const gst[] = {"libgstreamer-1.0.so.0", "libgstreamer-1.0.so", NULL};
    /* This build has no MusicKit playback host. Only an integrated and
     * verified device session could ever substantiate a positive result. */
    return snprintf(out, size, "{\"catalogTokenPresent\":%s,\"wpeCandidate\":%s,"
                    "\"gstreamerCandidate\":%s,\"musicKitIntegrated\":false,"
                    "\"authorization\":\"unchecked\",\"protectedMedia\":\"unchecked\","
                    "\"playable\":false}", token_present ? "true" : "false",
                    apple_candidate(webkit) ? "true" : "false",
                    apple_candidate(gst) ? "true" : "false");
}
