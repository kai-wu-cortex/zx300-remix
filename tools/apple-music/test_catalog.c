/* SPDX-License-Identifier: MIT. Offline tests, no Apple key or token needed. */
#undef NDEBUG
#include <assert.h>
#include "catalog.h"
#include "artwork.h"

#define ART_HOST "https://is1-ssl.mzstatic.com/image/thumb/Music123/v4/ab/track.jpg/"
#define ART_URL ART_HOST "160x160bb.jpg"
#define SONG "{\"id\":\"42\",\"type\":\"songs\",\"attributes\":{" \
    "\"name\":\"潮汐\",\"artistName\":\"Artist\",\"albumName\":\"Sea\"," \
    "\"durationInMillis\":61300,\"artwork\":{\"url\":\"" ART_HOST "{w}x{h}bb.jpg\"}," \
    "\"url\":\"https://music.apple.com/cn/album/sea/8?i=42\"," \
    "\"previews\":[{\"url\":\"https://audio-ssl.itunes.apple.com/no-leak.m4a\"}]}}"

static cJSON *parse(const char *body, bool chart, int size) {
    char *wire = am_parse(body, strlen(body), "cn", chart);
    assert(wire && strlen(wire) + 1 < AM_WIRE_MAX && !strchr(wire, '\n'));
    assert(!strstr(wire, "no-leak") && !strstr(wire, "other.example"));
    cJSON *r = cJSON_Parse(wire);
    free(wire);
    assert(r && !strcmp(am_text(r,"status"), "ok"));
    cJSON *rows = cJSON_DetachItemFromObjectCaseSensitive(r, "items");
    cJSON_Delete(r);
    assert(cJSON_IsArray(rows) && cJSON_GetArraySize(rows) == size);
    return rows;
}

static void test_catalog(void) {
    assert(am_query("cn","search","潮汐"));
    assert(am_query("hk","charts",""));
    assert(!am_query("cn/../us","charts",""));
    assert(!am_query("gb","charts","you"));
    assert(!am_query("tw","search"," "));
    assert(!am_query("us","search","\n"));
    assert(!am_query("jp","play","42"));

    const char *charts = "{\"results\":{\"songs\":[{\"data\":[" SONG "]}]}}";
    cJSON *rows = parse(charts, true, 1), *row = cJSON_GetArrayItem(rows, 0);
    assert(!strcmp(am_text(row, "id"), "42") && !strcmp(am_text(row, "name"), "潮汐"));
    assert(!strcmp(am_text(row, "artist"), "Artist") && !strcmp(am_text(row, "album"), "Sea"));
    assert(cJSON_GetNumberValue(cJSON_GetObjectItem(row, "duration")) == 61300);
    assert(!strcmp(am_text(row, "artwork"), ART_URL));
    assert(!strcmp(am_text(row, "url"), "https://music.apple.com/cn/album/sea/8?i=42"));
    assert(cJSON_IsTrue(cJSON_GetObjectItem(row, "previewAvailable")));
    assert(!cJSON_GetObjectItem(row, "playParams"));
    cJSON_Delete(rows);

    const char *mixed = "{\"results\":{\"songs\":{\"data\":[" SONG "," SONG ","
        "{\"id\":\"002\",\"type\":\"songs\",\"attributes\":{\"name\":\"bad\"}},"
        "{\"id\":\"-1\",\"type\":\"songs\",\"attributes\":{\"name\":\"bad\"}},"
        "{\"id\":\"1\",\"type\":\"albums\",\"attributes\":{\"name\":\"bad\"}},"
        "{\"id\":\"27\",\"type\":\"songs\",\"attributes\":{\"name\":\"Track\","
        "\"artwork\":{\"url\":\"https://other.example/image/thumb/{w}x{h}bb.jpg\"},"
        "\"previews\":[{\"url\":\"https://itunes.apple.com.other.example/no-leak\"}],"
        "\"url\":\"https://music.apple.com@other.example/not-apple\"}}]}}}\n";
    rows = parse(mixed, false, 2);
    row = cJSON_GetArrayItem(rows, 1);
    assert(!*am_text(row, "artwork") && !*am_text(row, "album"));
    assert(!strcmp(am_text(row, "url"), "https://music.apple.com/cn/song/27"));
    assert(cJSON_IsFalse(cJSON_GetObjectItem(row, "previewAvailable")));
    cJSON_Delete(rows);
    cJSON_Delete(parse("{\"results\":{}}", false, 0));
    const char *bad[] = {"", "{}", "{\"results\":{}}trailing", "{\"results\":{\"songs\":false}}",
        "{\"results\":{\"songs\":{\"data\":1}}}", "{\"results\":{},\"errors\":[{}]}", charts};
    for (size_t i = 0; i < sizeof(bad) / sizeof(*bad); i++)
        assert(!am_parse(bad[i], strlen(bad[i]), "cn", false));
    assert(!am_parse(charts, AM_BODY_MAX + 1, "cn", true));
    assert(!am_parse(charts, strlen(charts) - 1, "cn", true));

    char many[4096] = "{\"results\":{\"songs\":{\"data\":[";
    for (int i = 1; i <= 25; i++) {
        size_t n = strlen(many);
        snprintf(many+n, sizeof(many)-n, "%s{\"type\":\"songs\",\"id\":\"%d\",\"attributes\":{\"name\":\"Song\"}}",
                 i == 1 ? "" : ",", i);
    }
    strcat(many, "]}}}");
    rows = parse(many, false, 20);
    assert(!strcmp(am_text(cJSON_GetArrayItem(rows, 19), "id"), "20"));
    cJSON_Delete(rows);
}

static void test_images(void) {
    assert(am_art_url(ART_URL));
    assert(am_art_url("https://is12.mzstatic.com/image/thumb/foo/160x160bb.jpg"));
    const char *bad[] = {"https://is1-ssl.mzstatic.com.other.example/image/thumb/x/160x160bb.jpg",
        "https://is1-ssl.mzstatic.com@other.example/image/thumb/x/160x160bb.jpg",
        "https://other.example@is1-ssl.mzstatic.com/image/thumb/x/160x160bb.jpg",
        "https://a.mzstatic.com/image/thumb/x/160x160bb.jpg",
        "http://is1.mzstatic.com/image/thumb/x/160x160bb.jpg",
        ART_URL "?param=1", ART_HOST "2400x2400bb.jpg", ART_HOST "../160x160bb.jpg"};
    for (size_t i = 0; i < sizeof(bad) / sizeof(*bad); i++) assert(!am_art_url(bad[i]));
    /* A minimal frame/scan skeleton exercises the header validator, not a decoder. */
    unsigned char jpeg[] = {0xff,0xd8,0xff,0xc0,0,11,8,0,160,0,160,1,1,0x11,0,
                            0xff,0xda,0,8,1,1,0,0,63,0,0x22,0xff,0,0x11,0xff,0xd9};
    assert(am_jpeg(jpeg, sizeof(jpeg)));
    for (size_t n = 0; n < sizeof(jpeg); n++) assert(!am_jpeg(jpeg,n));
    assert(!am_jpeg(jpeg, AM_ART_MAX + 1));
    jpeg[3] = 0xc2;
    assert(am_jpeg(jpeg, sizeof(jpeg)));
    jpeg[10] = 161;
    assert(!am_jpeg(jpeg, sizeof(jpeg)));
    jpeg[10] = 160;
    jpeg[7] = 1;
    assert(!am_jpeg(jpeg, sizeof(jpeg)));
    jpeg[7] = 0;
    jpeg[16] = 0xdc;
    assert(!am_jpeg(jpeg, sizeof(jpeg)));
}

int main(void) {
    test_catalog();
    test_images();
    puts("Apple Music catalog and thumbnail fixtures passed");
    return 0;
}
