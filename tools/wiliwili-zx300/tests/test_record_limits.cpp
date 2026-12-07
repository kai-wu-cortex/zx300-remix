#define ZX300_FBDEV
#include "utils/zx300_cache.hpp"
#include <cassert>
#include <fcntl.h>
int main(){
 char dir[]="/tmp/wili-record-limits-XXXXXX";assert(mkdtemp(dir));zx300cache::directory=dir;
 assert(zx300cache::begin("/local.mp4","local",true).empty());
 assert(zx300cache::begin("https://example.test/video","external audio",false).empty());
 std::string extra=zx300cache::begin("https://example.test/video","test",true);assert(!extra.empty());
 std::string path=zx300cache::active;int f=open(path.c_str(),O_WRONLY);assert(f>=0);assert(!ftruncate(f,256LL*1024*1024));close(f);
 assert(zx300cache::full());assert(zx300cache::active.empty());
 f=open(path.c_str(),O_WRONLY);assert(f>=0);assert(!ftruncate(f,2LL*1024*1024*1024));close(f);
 assert(zx300cache::begin("https://example.test/video","over quota",true).empty());
 unlink(path.c_str());unlink((path+".title").c_str());rmdir(dir);puts("Record limits: local/external-audio exclusion, per-file and total guards passed");
}
