// SPDX-License-Identifier: MIT
#include "sony_catalog.hpp"
#undef NDEBUG
#include <cassert>
using namespace sony_catalog;

struct Fixture {
    unsigned revision=19, id=312, calls=0;
    bool revisionError=false,missing=false,churn=false;
    int GetRevision(unsigned &v){
        if(churn)++revision;
        v=revision;
        return revisionError?16:0;
    }
    int GetIdByFilePath(const char *path,unsigned &out){
        assert(!std::strcmp(path,"/data/mnt/internal/MUSIC/ZXStream-Y0r3Q9/track.flac"));
        ++calls;
        out=id;
        return missing?1:0;
    }
};
int main(){
    Path p={};
    assert(p.make("ZXStream-0abcde",false));
    assert(!std::strcmp(p.name,"/contents/MUSIC/ZXStream-0abcde/track.mp3"));
    assert(!std::strcmp(p.catalog,"/data/mnt/internal/MUSIC/ZXStream-0abcde/track.mp3"));
    const char *bad[]={nullptr,"","ZXStream-a/bcde","ZXStream-..abcd","ZXStream-12345",
        "ZXStream-1234567","ZXStream-12345\n","ZXStream-123456/","NetEase","zxstream-Y0r3Q9"};
    for(auto b:bad)assert(!p.make(b,true)&&!p.name[0]&&!p.catalog[0]);
    assert(p.make("ZXStream-Y0r3Q9",true));
    Fixture f;
    Entry e={};
    auto tick=[](){return true;};
    assert(resolve(f,p.catalog,e,tick,2)&&e.id==312&&e.revision==19&&f.calls==2);
    assert(!resolve(f,p.catalog,e,[](){return false;},32)&&!e.id);
    assert(!resolve(f,p.catalog,e,[&](){++f.revision;return true;},3)&&!e.id);
    assert(!resolve(f,p.catalog,e,[&](){++f.id;return true;},3)&&!e.id);
    f.churn=true;
    assert(!resolve(f,p.catalog,e,tick,2)&&!e.id);
    f.churn=false;
    f.missing=true;
    assert(resolve(f,p.catalog,e,[&](){f.missing=false;return true;},3)&&e.id==f.id);
    assert(!resolve(f,p.catalog,e,[&](){f.missing=!f.missing;return true;},4)&&!e.id);
    f.missing=false;
    f.revisionError=true;
    assert(!resolve(f,p.catalog,e,tick,2)&&!e.id);
    f.revisionError=false;
    f.id=~0u;
    assert(!resolve(f,p.catalog,e,tick,2)&&!e.id);
    f.id=0;
    assert(!resolve(f,p.catalog,e,tick,2)&&!e.id);
    assert(!resolve(f,p.catalog,e,tick,33)&&!e.id);
    std::puts("CATALOG_TEST_OK path, late entry, cancellation, revision and ID stability");
}
