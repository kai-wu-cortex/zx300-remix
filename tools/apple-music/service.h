/* SPDX-License-Identifier: MIT
 * Capability-scoped Apple Music routes. No NetEase jobs, IDs, cache or
 * playback session are shared. Retain one page and a bounded artwork LRU.
 */
#pragma once
#ifndef APPLE_MOCK_PROCESS
#include "process.h"
#endif
#include "runtime.h"
#define APPLE_COVERS 6
struct apple_cover {
    int row;
    size_t size;
    unsigned char *data;
    uint64_t used;
};
static struct {
    unsigned id;
    uint64_t expiry;
    struct apple_process process;
    cJSON *page;
    const char *state;
    int fetching; /* row index + 1, zero for catalog */
    unsigned failed;
    struct apple_cover covers[APPLE_COVERS];
} apple;
static unsigned apple_serial;

static void apple_clear(void) {
    apple_stop(&apple.process);
    for (int i = 0; i < APPLE_COVERS; ++i) free(apple.covers[i].data);
    cJSON_Delete(apple.page);
    memset(&apple, 0, sizeof(apple));
}

static void apple_finish_cover(int result) {
    struct apple_process *p = &apple.process;
    int row = apple.fetching - 1;
    unsigned char *data = result == 1 && p->size ? malloc(p->size) : NULL;
    if (!data) { apple.failed |= 1u << row; return; }
    memcpy(data, p->bytes, p->size);
    int oldest = 0;
    for (int i = 0; i < APPLE_COVERS; ++i) {
        if (!apple.covers[i].data) { oldest = i; break; }
        if (apple.covers[i].used < apple.covers[oldest].used) oldest = i;
    }
    free(apple.covers[oldest].data);
    apple.covers[oldest] = (struct apple_cover){row, p->size, data, now()};
}

static void apple_finish_page(int result) {
    struct apple_process *p = &apple.process;
    apple.state = "invalid_response";
    if (result == -2) { apple.state = "timeout"; return; }
    if (!p->size) { apple.state = "network_error"; return; }
    p->bytes[p->size] = 0;
    cJSON *page = cJSON_ParseWithOpts((char *)p->bytes, NULL, 1);
    const char *state = nstr(page, "status");
    cJSON *rows = cJSON_GetObjectItemCaseSensitive(page, "items");
    if (result == 1 && !strcmp(state, "ok") && cJSON_IsArray(rows) && cJSON_GetArraySize(rows) <= 20) {
        apple.page = page;
        apple.state = "ok";
        return;
    }
    const char *errors[] = {"developer_token_required", "developer_token_rejected",
        "access_denied", "rate_limited", "network_error", "http_error", "timeout",
        "invalid_query", "offline", "clock_required"};
    for (size_t i = 0; i < sizeof(errors)/sizeof(*errors); i++)
        if (!strcmp(state, errors[i])) apple.state = errors[i];
    cJSON_Delete(page);
}

static void apple_tick(void) {
    if (!apple.id) return;
    if (native.active || now() >= apple.expiry) { apple_clear(); return; }
    if (!apple.process.pid) return;
    int result = apple_read(&apple.process);
    if (!result) return;
    if (apple.fetching) apple_finish_cover(result);
    else apple_finish_page(result);
    apple.fetching = 0;
    apple_stop(&apple.process);
}

static bool apple_valid_query(const char *store, const char *kind, const char *term) {
    if (strcmp(store, "cn") && strcmp(store, "hk") && strcmp(store, "tw") &&
        strcmp(store, "us") && strcmp(store, "gb") && strcmp(store, "jp")) return false;
    if (!strcmp(kind, "charts")) return !*term;
    if (strcmp(kind, "search") || !*term || strlen(term) > 256) return false;
    for (const unsigned char *p = (const unsigned char *)term; *p; ++p)
        if (*p < 32 || *p == 127) return false;
    return term[strspn(term, " ")] != 0;
}

static int apple_request(const char *body, char **reply) {
    if (strlen(body) > 1024 || strstr(body, "\\u0000")) return 400;
    cJSON *args = cJSON_ParseWithOpts(body, NULL, 1);
    const char *store = nstr(args, "store"), *kind = nstr(args, "kind"), *term = nstr(args, "term");
    if (!cJSON_IsString(cJSON_GetObjectItemCaseSensitive(args, "term")) ||
        !apple_valid_query(store, kind, term)) { cJSON_Delete(args); return 400; }
    apple_clear();
    if (!++apple_serial) ++apple_serial;
    apple.id = apple_serial;
    apple.expiry = now() + 600000;
    char net[64];
    native_line("/tmp/zx300-pan-r22/status", net, sizeof(net));
    if (!apple_configured()) apple.state = "developer_token_required";
    else if (strcmp(net, "connected")) apple.state = "offline";
    else if (!network_clock_ready(time(NULL))) apple.state = "clock_required";
    else apple.state = apple_start(&apple.process, store, kind, term) ? "loading" : "network_error";
    cJSON_Delete(args);
    char data[32];
    snprintf(data, sizeof(data), "{\"id\":%u}", apple.id);
    *reply = strdup(data);
    return *reply ? 202 : 503;
}

/* Resolve only IDs from the current page. Never accept a client URL. */
static int apple_route(int fd, const char *method, const char *path,
                       const char *body, bool unavailable, char **reply) {
    if (!strcmp(method, "POST") && !strcmp(path, "close")) { apple_clear(); return 204; }
    if (native.active || unavailable) return 409;
    /* Independent of any catalog job, including its expiry and result. */
    if (!strcmp(method, "GET") && !strcmp(path, "runtime")) {
        char data[256];
        int n = apple_runtime_report(data, sizeof(data), apple_configured());
        if (n < 0 || (size_t)n >= sizeof(data)) return 503;
        *reply = strdup(data);
        return *reply ? 200 : 503;
    }
    if (!strcmp(method, "POST") && !strcmp(path, "request")) return apple_request(body, reply);
    if (!apple.id || strcmp(method, "GET")) return 404;
    char id[16];
    snprintf(id, sizeof(id), "%u", apple.id);
    if (!strncmp(path, "status/", 7) && !strcmp(path + 7, id)) {
        if (apple.page) *reply = cJSON_PrintUnformatted(apple.page);
        else {
            char data[96];
            snprintf(data, sizeof(data), "{\"status\":\"%s\",\"items\":[]}", apple.state);
            *reply = strdup(data);
        }
        return *reply ? 200 : 503;
    }
    bool probe = !strncmp(path, "art-ready/", 10);
    bool image = probe || !strncmp(path, "art/", 4);
    if (!apple.page || (!image && strncmp(path, "qr/", 3))) return 404;
    const char *key = path + (probe ? 10 : image ? 4 : 3);
    size_t size = strlen(id);
    if (strncmp(key, id, size) || key[size] != '/') return 404;
    key += size + 1;
    size_t n = strspn(key, "0123456789");
    if (!n || n > 18) return 404;
    if (key[n]) {
        if (!image || strncmp(key + n, "?r=", 3)) return 404;
        const char *retry = key + n + 3;
        size_t digits = strspn(retry, "0123456789");
        if (!digits || digits > 3 || retry[digits]) return 404;
    }
    cJSON *rows = cJSON_GetObjectItemCaseSensitive(apple.page, "items");
    for (int i = 0; i < cJSON_GetArraySize(rows); ++i) {
        cJSON *row = cJSON_GetArrayItem(rows, i);
        const char *song = nstr(row, "id");
        if (strlen(song) != n || strncmp(key, song, n)) continue;
        apple.expiry = now() + 600000;
        if (!image) {
            const char *url = nstr(row, "url");
            const char prefix[] = "https://music.apple.com/";
            if (strncmp(url, prefix, sizeof(prefix)-1)) return 404;
            char bits[57*57+1];
            int dimension = native_qr_encode(url, bits, sizeof(bits));
            if (!dimension) return 422;
            native_reply(fd, 200, "text/plain", bits, (size_t)dimension*dimension);
            return 0;
        }
        const char *url = nstr(row, "artwork");
        if (!*url || (apple.failed & (1u << i))) return 404;
        for (int k = 0; k < APPLE_COVERS; ++k) {
            struct apple_cover *c = &apple.covers[k];
            if (!c->data) continue;
            /* Albums often repeat in search results and the charts. */
            if (c->row != i && strcmp(url, nstr(cJSON_GetArrayItem(rows,c->row), "artwork"))) continue;
            c->used = now();
            if (probe) native_reply(fd, 200, "text/plain", "ready", 5);
            else native_reply(fd, 200, "image/jpeg", c->data, c->size);
            return 0;
        }
        if (!apple.process.pid && apple_start(&apple.process, NULL, NULL, url)) apple.fetching = i+1;
        if (probe) {
            native_reply(fd, 202, "text/plain", "loading", 7);
            return 0;
        }
        return 202;
    }
    return 404;
}
