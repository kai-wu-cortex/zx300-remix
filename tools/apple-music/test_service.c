/* SPDX-License-Identifier: MIT. Exercise the production router on host,
 * substituting only time, network status, HTTP writes and child execution. */
#undef NDEBUG
#include <assert.h>
#include <stdint.h>
#include <time.h>
#include <stdlib.h>
#include <string.h>
#include "catalog.h"
#include "artwork.h"
#include "qrcodegen.h"

#define APPLE_MOCK_PROCESS 1
static struct {bool active;} native;
static uint64_t ms = 100;
static bool online = true, valid_clock = true, configured = true;
static bool apple_configured(void) { return configured; }
static int code;
static size_t response_size;
static unsigned starts;
static uint64_t now(void) {return ms;}
static bool network_clock_ready(time_t t) {(void)t; return valid_clock;}
static void native_line(const char *path, char *out, size_t size) {
    (void)path;
    snprintf(out, size, "%s", online ? "connected" : "off");
}
static void native_reply(int fd, int status, const char *mime, const void *data, size_t length) {
    (void)fd;
    assert(data && length && mime);
    code = status; response_size = length;
}
static int native_qr_encode(const char *text, char *out, size_t capacity) {
    uint8_t tmp[qrcodegen_BUFFER_LEN_FOR_VERSION(10)], bits[qrcodegen_BUFFER_LEN_FOR_VERSION(10)];
    assert(qrcodegen_encodeText(text,tmp,bits,qrcodegen_Ecc_MEDIUM,1,10,qrcodegen_Mask_AUTO,true));
    int n = qrcodegen_getSize(bits);
    assert((size_t)n*n < capacity);
    for (int y=0; y<n; ++y) for (int x=0; x<n; ++x) out[y*n+x] = qrcodegen_getModule(bits,x,y)?'1':'0';
    out[n*n] = 0; return n;
}
struct apple_process { int pid; size_t size; unsigned char *bytes; };
static bool apple_start(struct apple_process *p,const char *store,const char *kind,const char *arg) {
    assert(!p->pid && (store ? am_query(store,kind,arg) : am_art_url(arg)));
    starts++; p->pid = 1; return true;
}
static void apple_stop(struct apple_process *p) {
    free(p->bytes); *p = (struct apple_process){0};
}
static int outcome;
static int apple_read(struct apple_process *p) { (void)p; return outcome; }
static bool wpe, gst;
static unsigned probes;
static bool fake_library(const char *path) {
    assert(!strstr(path,"token") && !strstr(path,".p8"));
    ++probes;
    return (wpe && !strcmp(path,"/system/vendor/rockbox-zx300/apple-music/lib/libWPEWebKit-2.0.so.1")) ||
           (gst && !strcmp(path,"/usr/lib/libgstreamer-1.0.so.0"));
}
#define APPLE_RUNTIME_FILE fake_library
#define nstr am_text
#include "service.h"

static void complete(const char *payload, int result) {
    assert(apple.process.pid);
    apple.process.bytes = (unsigned char*)strdup(payload);
    apple.process.size = strlen(payload);
    outcome = result; apple_tick(); outcome = 0;
    assert(!apple.process.pid);
}

static void request(const char *method, const char *path, const char *body, int expected, const char *contains) {
    char *reply = NULL;
    code = 0;
    int rc = apple_route(1, method, path, body, false, &reply);
    assert((rc ? rc : code) == expected);
    if (contains) assert(reply && strstr(reply, contains));
    free(reply);
}

static void check_runtime(void) {
    unsigned before = starts;
    unsigned id = apple.id;
    uint64_t expiry = apple.expiry;
    int pid = apple.process.pid;
    probes = 0;
    char *reply = NULL;
    assert(apple_route(1,"GET","runtime","",false,&reply)==200 && reply);
    assert(probes && probes<=40 && !strchr(reply,'/') && !strstr(reply,".p8"));
    cJSON *data = cJSON_ParseWithOpts(reply,NULL,1);
    assert(cJSON_IsObject(data) && cJSON_GetArraySize(data)==7);
    assert(cJSON_IsTrue(cJSON_GetObjectItem(data,"catalogTokenPresent")) == configured);
    assert(cJSON_IsTrue(cJSON_GetObjectItem(data,"wpeCandidate")) == wpe);
    assert(cJSON_IsTrue(cJSON_GetObjectItem(data,"gstreamerCandidate")) == gst);
    assert(cJSON_IsFalse(cJSON_GetObjectItem(data,"musicKitIntegrated")));
    assert(!strcmp(nstr(data,"authorization"),"unchecked"));
    assert(!strcmp(nstr(data,"protectedMedia"),"unchecked"));
    assert(cJSON_IsFalse(cJSON_GetObjectItem(data,"playable")));
    cJSON_Delete(data);
    free(reply);
    assert(before==starts && apple.id==id && apple.expiry==expiry && apple.process.pid==pid);
}

#define ASK "{\"kind\":\"charts\",\"store\":\"cn\",\"term\":\"\"}"
#define ART "https://is1-ssl.mzstatic.com/image/thumb/Music/x/160x160bb.jpg"
int main(int argc, char **argv) {
    if (argc == 3) {
        /* Test fixtures may be piped in. Never read a key or developer token. */
        unsigned char *blob = malloc(AM_BODY_MAX + 1);
        FILE *in = fopen(argv[2], "rb"); assert(in);
        size_t n = fread(blob,1,AM_BODY_MAX+1,in); fclose(in);
        if (!strcmp(argv[1],"jpeg")) { assert(am_jpeg(blob,n)); free(blob); return 0; }
        char *wire = am_parse((char*)blob,n,"cn",!strcmp(argv[1],"charts")); assert(wire);
        free(blob);
        request("POST","request",ASK,202,NULL); complete(wire,1); free(wire);
        assert(apple.page);
        cJSON *row;
        cJSON_ArrayForEach(row,cJSON_GetObjectItem(apple.page,"items")) {
            char bits[57*57+1];
            assert(native_qr_encode(nstr(row,"url"),bits,sizeof(bits)));
            cJSON_AddStringToObject(row,"testQR",bits);
        }
        wire = cJSON_PrintUnformatted(apple.page); assert(wire); puts(wire);
        free(wire); apple_clear(); return 0;
    }
    native.active = true;
    request("POST","request",ASK,409,NULL);
    request("GET","runtime","",409,NULL);
    native.active = false;
    char *reply = NULL;
    assert(apple_route(1,"GET","runtime","",true,&reply)==409 && !reply);
    request("POST","runtime","",404,NULL);
    request("GET","runtime?path=other","",404,NULL);
    assert(!probes);
    for (int combination=0; combination<8; ++combination) {
        configured=combination&1; wpe=combination&2; gst=combination&4;
        check_runtime();
    }
    request("POST","request","null",400,NULL);
    request("POST","request","{\"kind\":\"search\",\"store\":\"xx\",\"term\":\"a\"}",400,NULL);
    request("POST","request","{\"kind\":\"charts\",\"store\":\"us\",\"term\":\"a\"}",400,NULL);
    request("POST","request","{\"kind\":\"search\",\"store\":\"cn\",\"term\":\"x\\u0000y\"}",400,NULL);
    request("GET","request",ASK,404,NULL);
    online=false; request("POST","request",ASK,202,"\"id\":1");
    request("GET","status/1","",200,"offline"); assert(!starts);
    online=true;valid_clock=false;request("POST","request",ASK,202,NULL);
    request("GET","status/2","",200,"clock_required");assert(!starts);
    valid_clock=true;request("POST","request",ASK,202,NULL);
    check_runtime(); /* A local probe cannot cancel a page already in flight. */
    apple_tick();request("GET","status/3","",200,"loading");assert(starts==1);
    complete("{\"status\":\"developer_token_rejected\",\"items\":[]}",-1);
    request("GET","status/3","",200,"developer_token_rejected");
    request("POST","request",ASK,202,NULL);complete("",-2);
    request("GET","status/4","",200,"timeout");
    request("POST","request",ASK,202,NULL);complete("{\"status\":\"ok\"}junk",1);
    request("GET","status/5","",200,"invalid_response");
    request("POST","request","{\"kind\":\"search\",\"store\":\"cn\",\"term\":\"hello\"}",202,NULL);
    complete("{\"status\":\"ok\",\"items\":[{\"id\":\"42\",\"url\":\"https://music.apple.com/cn/song/42\",\"artwork\":\"" ART "\"},"
             "{\"id\":\"99\",\"artwork\":\"" ART "\"}]}\n",1);
    request("GET","status/5","",404,NULL);request("GET","status/6","",200,"song/42");
    request("GET","qr/6/42","",200,NULL);assert(response_size>=21*21);
    request("GET","qr/6/43","",404,NULL);request("GET","qr/6/42/","",404,NULL);
    request("GET","art/6/42?r=evil","",404,NULL);request("GET","art/6/42?r=","",404,NULL);
    request("GET","art-ready/6/42","",202,NULL);assert(apple.fetching==1);
    request("GET","art-ready/6/42?r=1","",202,NULL);
    complete("jpeg",1);request("GET","art-ready/6/42","",200,NULL);
    request("GET","art/6/42","",200,NULL);assert(response_size==4);
    unsigned before = starts;
    request("GET","art-ready/6/99","",200,NULL);
    request("GET","art/6/99","",200,NULL);assert(response_size==4 && before==starts);
    request("POST","close","",204,NULL);
    assert(!apple.page && !apple.covers[0].data && !apple.id);
    request("GET","art/6/42","",404,NULL);
    request("POST","request",ASK,202,NULL);request("POST","request",ASK,202,NULL);
    request("GET","status/7","",404,NULL);ms+=600001;apple_tick();
    assert(!apple.id && !apple.process.pid);
    configured=false;online=false;
    request("POST","request",ASK,202,NULL);
    request("GET","status/9","",200,"developer_token_required");assert(!apple.process.pid);
    apple_clear();
    puts("Apple request, cancellation, error, QR, artwork and cleanup checks passed");
}
