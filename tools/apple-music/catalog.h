/* SPDX-License-Identifier: MIT
 * Metadata shared by the standalone Apple Music worker and its fixture tests.
 * See https://developer.apple.com/documentation/applemusicapi/charts
 */
#ifndef ZX300_APPLE_CATALOG_H
#define ZX300_APPLE_CATALOG_H

#include "cJSON.h"
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define AM_BODY_MAX (512u * 1024u)
#define AM_WIRE_MAX (64u * 1024u)
#define AM_PAGE_SIZE 20

static const char *am_text(const cJSON *obj, const char *key) {
    const cJSON *s = cJSON_GetObjectItemCaseSensitive(obj, key);
    return cJSON_IsString(s) ? s->valuestring : "";
}

static bool am_clean(const char *s, size_t bound) {
    size_t len = strlen(s);
    if (len > bound) return false;
    for (size_t i = 0; i < len; i++)
        if ((unsigned char)s[i] < 32 || s[i] == 127) return false;
    return true;
}

static bool am_query(const char *store, const char *mode, const char *term) {
    if (strcmp(store, "cn") && strcmp(store, "us") && strcmp(store, "hk") &&
        strcmp(store, "jp") && strcmp(store, "tw") && strcmp(store, "gb")) return false;
    if (!strcmp(mode, "charts")) return !*term;
    return !strcmp(mode, "search") && am_clean(term, 256) && term[strspn(term, " ")] != 0;
}

/* Never forward credentials, playback parameters or untrusted hosts to Qt.
 * Artwork and preview metadata have separate hosts from the song link. */
static const char *am_path(const char *url, const char *domain, bool subdomains) {
    if (strncmp(url, "https://", 8)) return NULL;
    const char *host = url + 8, *path = strchr(host, '/');
    if (!path || !path[1]) return NULL;
    size_t len = (size_t)(path - host), suffix = strlen(domain);
    if (len < suffix || len > 253 || memcmp(path - suffix, domain, suffix)) return NULL;
    if (len != suffix && (!subdomains || len < suffix + 2 || host[len - suffix - 1] != '.'))
        return NULL;
    if (host[0] == '.' || strspn(host, "abcdefghijklmnopqrstuvwxyz0123456789.-") != len)
        return NULL;
    for (const char *s = path; *s; s++)
        if ((unsigned char)*s <= 32 || *s == 127 || *s == '\\' || *s == '"') return NULL;
    return path;
}

/* The art subprocess receives only a URL obtained from the filtered catalog,
 * but independently checks the same contract before opening a socket. */
static bool am_art_url(const char *url) {
    const char *path = am_path(url, "mzstatic.com", true);
    if (!path || strlen(url) >= 512 || strncmp(url, "https://is", 10)) return false;
    const char *host = url + 10;
    size_t digits = strspn(host, "0123456789");
    if (!digits || digits > 3) return false;
    host += digits;
    if (!strncmp(host, "-ssl", 4)) host += 4;
    if (strncmp(host, ".mzstatic.com/", 14) || strncmp(path, "/image/thumb/", 13) ||
        strstr(path, "/../") || strstr(path, "/./") || strstr(path, "//") ||
        strcmp(strrchr(path, '/'), "/160x160bb.jpg")) return false;
    const char *legal = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/+-_.,=~";
    return strspn(path, legal) == strlen(path);
}

/* Decode only a thumbnail. Templates with different geometry must not fall
 * through and load an original-size image on the player. */
static void am_artwork(const char *url, char out[512]) {
    const char *path = am_path(url, "mzstatic.com", true);
    out[0] = 0;
    if (!path || strncmp(path, "/image/thumb/", 13)) return;
    const char *size = strrchr(path, '/') + 1;
    if (strncmp(size, "{w}x{h}", 7)) return;
    size_t n = (size_t)(size - url);
    if (n + sizeof("160x160bb.jpg") > 512 || strcspn(url, "{}?#") < n) return;
    memcpy(out, url, n);
    memcpy(out + n, "160x160bb.jpg", sizeof("160x160bb.jpg"));
    if (!am_art_url(out)) out[0] = 0;
}

static bool am_has_preview(const cJSON *attributes) {
    const cJSON *preview;
    cJSON_ArrayForEach(preview, cJSON_GetObjectItemCaseSensitive(attributes, "previews")) {
        const char *s = am_text(preview, "url");
        if (am_path(s, "itunes.apple.com", true) || am_path(s, "mzstatic.com", true))
            return true;
    }
    return false;
}

/* Return a fresh object containing only the fixed UI contract. Malformed
 * rows are skipped. Allocation failure aborts the whole response. */
static bool am_add_song(cJSON *items, const cJSON *song, const char *store) {
    const cJSON *a = cJSON_GetObjectItemCaseSensitive(song, "attributes");
    const char *id = am_text(song, "id"), *name = am_text(a, "name");
    const char *artist = am_text(a, "artistName"), *album = am_text(a, "albumName");
    if (strcmp(am_text(song, "type"), "songs") || !cJSON_IsObject(a) ||
        !*id || *id == '0' || strlen(id) > 18 || id[strspn(id, "0123456789")] ||
        !*name || !am_clean(name, 512) || !am_clean(artist, 256) || !am_clean(album, 256))
        return true;

    const cJSON *seen;
    cJSON_ArrayForEach(seen, items) if (!strcmp(am_text(seen, "id"), id)) return true;
    char artwork[512], short_url[80];
    am_artwork(am_text(cJSON_GetObjectItemCaseSensitive(a, "artwork"), "url"), artwork);
    const char *url = am_text(a, "url"), *path = am_path(url, "music.apple.com", false);
    /* A version-10-M QR holds 213 bytes. Long localized album slugs can
     * exceed that, so build a first-party song link using the checked ID. */
    if (!path || strncmp(path + 1, store, 2) || path[3] != '/' || strlen(url) > 200 ||
        (strncmp(path + 4, "album/", 6) && strncmp(path + 4, "song/", 5))) {
        snprintf(short_url, sizeof(short_url), "https://music.apple.com/%s/song/%s", store, id);
        url = short_url;
    }
    double duration = cJSON_GetNumberValue(cJSON_GetObjectItemCaseSensitive(a, "durationInMillis"));
    if (!isfinite(duration) || duration < 0 || duration > 86400000) duration = 0;
    cJSON *row = cJSON_CreateObject();
    if (!row || !cJSON_AddStringToObject(row, "id", id) ||
        !cJSON_AddStringToObject(row, "name", name) ||
        !cJSON_AddStringToObject(row, "artist", artist) ||
        !cJSON_AddStringToObject(row, "album", album) ||
        !cJSON_AddNumberToObject(row, "duration", (int)duration) ||
        !cJSON_AddStringToObject(row, "artwork", artwork) ||
        !cJSON_AddStringToObject(row, "url", url) ||
        !cJSON_AddBoolToObject(row, "previewAvailable", am_has_preview(a)) ||
        !cJSON_AddItemToArray(items, row)) {
        cJSON_Delete(row);
        return false;
    }
    return true;
}

/* Apple returns results.songs.data for searches and results.songs[0].data
 * for charts. A search may return an empty results object. */
static char *am_parse(const char *body, size_t len, const char *store, bool chart) {
    if (!body || !len || len > AM_BODY_MAX || memchr(body, 0, len)) return NULL;
    const char *end = NULL;
    cJSON *root = cJSON_ParseWithLengthOpts(body, len, &end, false);
    if (!root) return NULL;
    while (end < body + len && strchr(" \r\n\t", *end)) end++;
    cJSON *reply = NULL;
    char *wire = NULL;
    const cJSON *results = cJSON_GetObjectItemCaseSensitive(root, "results");
    if (end != body + len || !cJSON_IsObject(results) || cJSON_GetObjectItemCaseSensitive(root, "errors"))
        goto done;
    const cJSON *songs = cJSON_GetObjectItemCaseSensitive(results, "songs");
    if (chart && cJSON_IsArray(songs)) songs = cJSON_GetArrayItem(songs, 0);
    const cJSON *data = cJSON_GetObjectItemCaseSensitive(songs, "data");
    if ((songs && (!cJSON_IsObject(songs) || !cJSON_IsArray(data))) || (chart && !songs))
        goto done;
    reply = cJSON_CreateObject();
    if (!reply || !cJSON_AddStringToObject(reply, "status", "ok")) goto done;
    cJSON *items = cJSON_AddArrayToObject(reply, "items");
    if (!items) goto done;
    const cJSON *row;
    cJSON_ArrayForEach(row, data) {
        if (!am_add_song(items, row, store)) goto done;
        if (cJSON_GetArraySize(items) == AM_PAGE_SIZE) break;
    }
    wire = malloc(AM_WIRE_MAX);
    if (wire && !cJSON_PrintPreallocated(reply, wire, AM_WIRE_MAX - 1, false)) {
        free(wire);
        wire = NULL;
    }
done:
    cJSON_Delete(reply);
    cJSON_Delete(root);
    return wire;
}

#endif
