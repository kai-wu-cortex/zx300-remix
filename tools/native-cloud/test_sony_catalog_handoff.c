/* SPDX-License-Identifier: MIT. No Sony process, network or filesystem. */
#undef NDEBUG
#include <assert.h>
#include "sony_stream_parent.h"
static unsigned takes;
bool sp_take(struct sp_parent *p,const struct sp_source *s,const struct sp_selection *v,uint64_t now){
    assert(p->armed&&s->grant.entry==23451&&v->wired==44&&(now==1210||now==5999));
    ++takes;return true;
}
#include "sony_catalog_handoff.h"
static bool readback(void *context,struct sc_observation *o){
    *o=*(struct sc_observation *)context;return true;
}
int main(void){
    struct sc_slot slot={0};
    struct sp_parent p={.active=true,.armed=true};
    struct sc_observation o={.source={.song_id="123",
        .grant={9,1000,1,2,23451,1,1,12000,44,ZX_SONY_FLAC,99999,99}},
        .view={{"/contents/MUSIC/ZXStream-T8c5L2/track.flac",9},1,44,true,true},
        .revision=50,.observed_ms=1100};
    o.view.readback.uri[27]='/';
    assert(!sc_offer(&slot,&p,&o,readback,1200));
    o.view.readback.uri[27]='c';
    assert(!sc_offer(&slot,&p,&o,readback,1200));
    slot.bound_entry=23451;slot.bound_revision=49;
    assert(!sc_offer(&slot,&p,&o,readback,1200));
    slot.bound_revision=50;
    assert(sc_offer(&slot,&p,&o,readback,1200));
    assert(!sc_offer(&slot,&p,&o,readback,1200));
    cJSON *j=cJSON_CreateObject();
    assert(sc_status(&slot,1201,j));
    cJSON *a=cJSON_GetObjectItemCaseSensitive(j,"sonyCatalog");
    assert(!strcmp(cJSON_GetObjectItemCaseSensitive(a,"folder")->valuestring,"ZXStream-T8c5L2"));
    assert(cJSON_GetObjectItemCaseSensitive(a,"entry")->valuedouble==23451);
    const char *body="{\"entry\":23451,\"revision\":50}";
    const char *bad[]={"{}","{\"entry\":23451,\"revision\":51}",
        "{\"entry\":23451,\"revision\":50,\"path\":\"x\"}",
        "{\"entry\":23451,\"revision\":50}x","{\"entry\":23451,\"entry\":50}"};
    for(unsigned i=0;i<sizeof(bad)/sizeof(*bad);i++)assert(!sc_grant(&slot,1210,"9",bad[i],strlen(bad[i])));
    assert(!sc_grant(&slot,1210,"09",body,strlen(body)));
    struct sc_slot invalid=slot;
    assert(!sc_grant(&invalid,1451,"9",body,strlen(body))&&invalid.revoked);
    invalid=slot;assert(!sc_grant(&invalid,1099,"9",body,strlen(body))&&invalid.revoked);
    invalid=slot;o.view.released=false;assert(!sc_grant(&invalid,1210,"9",body,strlen(body)));
    o.view.released=true;assert(!sc_grant(&invalid,1210,"9",body,strlen(body))&&invalid.revoked);
    invalid=slot;o.revision++;assert(!sc_grant(&invalid,1210,"9",body,strlen(body))&&invalid.revoked);
    invalid=slot;o.revision--;o.source.grant.file++;assert(!sc_grant(&invalid,1210,"9",body,strlen(body))&&invalid.revoked);
    o.source.grant.file--;assert(!takes);
    char *reply=sc_grant(&slot,1210,"9",body,strlen(body));
    assert(reply&&strstr(reply,"\"armed\":true")&&strstr(reply,"\"remainingMs\":4790}")&&takes==1);free(reply);
    assert(!sc_grant(&slot,1210,"9",body,strlen(body))&&takes==1);
    assert(!sc_status(&slot,1210,j));
    struct sc_slot late={.bound_entry=23451,.bound_revision=50};
    o.observed_ms=5990;
    assert(sc_offer(&late,&p,&o,readback,5990));
    invalid=late;
    assert(!sc_grant(&invalid,6000,"9",body,strlen(body))&&invalid.revoked&&takes==1);
    reply=sc_grant(&late,5999,"9",body,strlen(body));
    assert(reply&&strstr(reply,"\"remainingMs\":1}")&&takes==2);free(reply);
    cJSON_Delete(j);
    puts("CATALOG_HANDOFF_OK");
}
