/* SPDX-License-Identifier: MIT. Compiled into cloud-music as early subcommands.
 * No catalog credentials are needed or sent to the artwork CDN. */
#ifndef ZX300_APPLE_WORKER_H
#define ZX300_APPLE_WORKER_H
#include "catalog.h"
#include "artwork.h"

#include "token_path.h"
#ifndef APPLE_CA_FILE
#define APPLE_CA_FILE "/system/vendor/rockbox-zx300/network/ca.pem"
#endif

static void am_clear(char *s, size_t len) {
    volatile char *p = s;
    while (len--) *p++ = 0;
}

/* Check header-safe encoding and file ownership only. Apple verifies claims
 * and signature. The signing key is never present on this player. */
static bool am_token(char *dst, size_t cap) {
    int fd = open(APPLE_TOKEN_FILE, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return false;
    struct stat st;
    bool regular = !fstat(fd, &st) && S_ISREG(st.st_mode) && (st.st_mode & 07777) == 0600 &&
                   st.st_uid == geteuid() && st.st_nlink == 1 && st.st_size > 20 && st.st_size < (off_t)cap;
    ssize_t n = regular ? read(fd, dst, cap - 1) : -1;
    close(fd);
    if (n < 1 || n != st.st_size || memchr(dst, 0, (size_t)n)) return false;
    while (n > 0 && (dst[n-1] == '\r' || dst[n-1] == '\n')) n--;
    dst[n] = 0;
    const char *p = dst;
    for (unsigned i = 0; i < 3; i++) {
        size_t k = strspn(p, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_");
        if (!k || p[k] != (i == 2 ? 0 : '.')) return false;
        p += k + 1;
    }
    return true;
}

struct am_buffer { char *data; size_t size, limit; };
static size_t am_write(char *data, size_t n, size_t count, void *user) {
    struct am_buffer *out = user;
    if (cancelled || (n && count > (out->limit - out->size) / n)) return 0;
    size_t len = n * count;
    char *next = realloc(out->data, out->size + len + 1);
    if (!next) return 0;
    out->data = next;
    memcpy(next + out->size, data, len);
    out->size += len;
    next[out->size] = 0;
    return len;
}

static bool am_init(void) {
    signal(SIGTERM, stop_request);
    signal(SIGINT, stop_request);
#ifndef APPLE_HOST_TEST
    if (!network_clock_ready(time(NULL)) || access(ROOT "/entropy-ready", R_OK)) return false;
#ifndef CLOUD_HOST_TEST
    mbedtls_platform_dev_random = "/dev/urandom";
#endif
#endif
    return curl_global_init(CURL_GLOBAL_DEFAULT) == CURLE_OK;
}

/* Separate curl easy handles per process. No cookie jar or shared URL input. */
static bool am_prepare(CURL *c, const char *url, struct am_buffer *out, long timeout) {
#define AM_OPTION(k,v) do { if (curl_easy_setopt(c, k, v) != CURLE_OK) return false; } while (0)
    AM_OPTION(CURLOPT_URL, url);
    AM_OPTION(CURLOPT_PROTOCOLS_STR, "https");
    AM_OPTION(CURLOPT_FOLLOWLOCATION, 0L);
    AM_OPTION(CURLOPT_PROXY, "");
    AM_OPTION(CURLOPT_SSL_VERIFYPEER, 1L);
    AM_OPTION(CURLOPT_SSL_VERIFYHOST, 2L);
    AM_OPTION(CURLOPT_CAINFO, APPLE_CA_FILE);
#ifndef APPLE_HOST_TEST
    AM_OPTION(CURLOPT_INTERFACE, "if!bnep0");
#endif
    AM_OPTION(CURLOPT_IPRESOLVE, CURL_IPRESOLVE_V4);
    AM_OPTION(CURLOPT_CONNECTTIMEOUT, 5L);
    AM_OPTION(CURLOPT_TIMEOUT, timeout);
    AM_OPTION(CURLOPT_NOSIGNAL, 1L);
    AM_OPTION(CURLOPT_NOPROGRESS, 0L);
    AM_OPTION(CURLOPT_XFERINFOFUNCTION, transfer);
    AM_OPTION(CURLOPT_MAXFILESIZE_LARGE, (curl_off_t)out->limit);
    AM_OPTION(CURLOPT_WRITEFUNCTION, am_write);
    AM_OPTION(CURLOPT_WRITEDATA, out);
#undef AM_OPTION
    return true;
}

static int am_catalog_main(int argc, char **argv) {
    const char *error = "invalid_query";
    char token[4096] = {0}, header[4140] = {0}, url[1024];
    struct am_buffer body = {.limit = AM_BODY_MAX};
    char *wire = NULL;
    bool initialized = false;
    CURL *c = NULL;
    struct curl_slist *headers = NULL;
    if (argc != 5 || !am_query(argv[2], argv[3], argv[4])) goto done;
    error = "developer_token_required";
    if (!am_token(token, sizeof(token))) goto done;
    error = "network_error";
    initialized = am_init();
    if (!initialized || !(c = curl_easy_init())) goto done;
    bool chart = !strcmp(argv[3], "charts");
    char *term = curl_easy_escape(c, argv[4], 0);
    if (!term) goto done;
    int n = snprintf(url, sizeof(url), "https://api.music.apple.com/v1/catalog/%s/%s?types=songs&limit=%d%s%s",
                     argv[2], argv[3], AM_PAGE_SIZE, chart ? "" : "&term=", term);
    curl_free(term);
    if (n < 0 || (size_t)n >= sizeof(url) || !am_prepare(c, url, &body, 15L)) goto done;
    snprintf(header, sizeof(header), "Authorization: Bearer %s", token);
    headers = curl_slist_append(NULL, header);
    if (!headers || curl_easy_setopt(c, CURLOPT_HTTPHEADER, headers) != CURLE_OK) goto done;
    if (curl_easy_perform(c) != CURLE_OK) goto done;
    long status = 0;
    curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &status);
    switch (status) {
    case 200:
        wire = am_parse(body.data, body.size, argv[2], chart);
        error = wire ? NULL : "invalid_response";
        break;
    case 401: error = "developer_token_rejected"; break;
    case 403: error = "access_denied"; break;
    case 429: error = "rate_limited"; break;
    default: error = "http_error"; break;
    }
done:
    if (c) curl_easy_cleanup(c);
    if (headers) am_clear(headers->data, strlen(headers->data));
    curl_slist_free_all(headers);
    am_clear(token, sizeof(token));
    am_clear(header, sizeof(header));
    free(body.data);
    if (initialized) curl_global_cleanup();
    if (error) printf("{\"status\":\"%s\",\"items\":[]}\n", error);
    else puts(wire);
    free(wire);
    return error ? 1 : 0;
}

static int am_art_main(int argc, char **argv) {
    if (argc != 3 || !am_art_url(argv[2]) || !am_init()) return 1;
    struct am_buffer body = {.limit = AM_ART_MAX};
    int rc = 1;
    CURL *c = curl_easy_init();
    long status = 0;
    char *mime = NULL;
    if (c && am_prepare(c, argv[2], &body, 9L) && curl_easy_perform(c) == CURLE_OK &&
        curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &status) == CURLE_OK && status == 200 &&
        curl_easy_getinfo(c, CURLINFO_CONTENT_TYPE, &mime) == CURLE_OK && mime &&
        !strncasecmp(mime, "image/jpeg", 10) && (!mime[10] || mime[10] == ';') &&
        am_jpeg((const unsigned char *)body.data, body.size) &&
        fwrite(body.data, 1, body.size, stdout) == body.size && !fflush(stdout)) rc = 0;
    if (c) curl_easy_cleanup(c);
    free(body.data);
    curl_global_cleanup();
    return rc;
}
#endif
