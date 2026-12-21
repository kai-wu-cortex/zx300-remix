// SPDX-License-Identifier: MIT
// Standalone, Sony 2.02 only. Link to the verified system libraries. Do not
// link a second C++ runtime. The default binary cannot scan or select a song.
// Sony's older libc++ lacks the optional verbose abort handler.
#define _LIBCPP_VERBOSE_ABORT(...) __builtin_abort()
#include <functional>
#include <memory>
#include <string>
#include <cstdio>
#include <atomic>
#include <pthread.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <unistd.h>

#if !defined(__arm__) || !defined(__ARM_PCS_VFP) || _LIBCPP_ABI_VERSION != 1
#error This client uses the Sony ARM hard-float libc++ v1 ABI
#endif

#if defined(ZX_CATALOG_TEST_LOOKUP) && defined(ZX_CATALOG_TEST_SCAN)
#error Build lookup and fixture registration separately
#endif

// Only the exported client calls used by this process. No home app objects
// or foreign vtables. The provider returns an owning reference by value.
#include "sony_catalog.hpp"

static_assert(sizeof(std::function<void()>)==24,"unexpected callback ABI");
static_assert(sizeof(std::string)==12,"unexpected string ABI");
static_assert(sizeof(std::shared_ptr<void>)==8,"unexpected reference ABI");
static_assert(sizeof(std::unique_ptr<pst::services::mediastore::MediaStoreClient>)==4,
              "unexpected store client ABI");

#if defined(ZX_CATALOG_TEST_LOOKUP) || defined(ZX_CATALOG_TEST_SCAN) || defined(ZX_CATALOG_TEST_INDEXER)
static bool internal_alias(){
    char dest[32]={};
    return readlink("/data/mnt/internal",dest,sizeof(dest))==9&&!std::strcmp(dest,"/contents");
}
#endif
#ifdef ZX_CATALOG_TEST_INDEXER
#include "sony_catalog_indexer.hpp"
#endif
#ifdef ZX_CATALOG_TEST_LOOKUP
static int lookup_test_track(pst::services::mediastore::MediaStoreService &store){
    if(!internal_alias())return 16;
    auto client=store.GetMediaStoreClient();
    if(!client||client->Connect()!=0)return 9;
    // Only the two dedicated test files. No enumeration or rescans.
    const char *paths[]={
        "/data/mnt/internal/MUSIC/ZX300-Remix-Audio-Test-20261209/2630211845.flac",
        "/data/mnt/internal/MUSIC/ZXStream-T8c5L2/track.flac"
    };
    unsigned confirmed=0;
    for(unsigned k=0;k<sizeof(paths)/sizeof(*paths);++k){
        unsigned before=0,after=0,id=0,other=0;
        int r1=client->GetRevision(before);
        int first=client->GetIdByFilePath(paths[k],id);
        usleep(120000);
        int second=client->GetIdByFilePath(paths[k],other);
        int r2=client->GetRevision(after);
        std::printf("CATALOG_LOOKUP form=%u status=%d,%d rev=%u rev_status=%d,%d stable=%d entry=%u\n",
                    k,first,second,before,r1,r2,before==after&&id==other,id);
        if(r1||r2||before!=after||first!=second||id!=other)break;
        if(!first&&sony_catalog::valid(id)){
            if(!k)confirmed=id;
            else if(confirmed&&id!=confirmed)std::puts("CATALOG_NEW_CONFIRMED");
        }
    }
    client->Disconnect();
    if(!confirmed)return 10;
    std::puts("CATALOG_ENTRY_CONFIRMED");
    return 0;
}
#endif

#ifdef ZX_CATALOG_TEST_SCAN
// Explicit lab build. Only the new, separately hash-verified silence
// fixture is accepted. No argv path and no full scan or reissue on timeout.
static int scan_fixture(pst::services::mediastore::MediaStoreService &store,
                        pst::services::mediascanner::MediaScanner &scanner){
    sony_catalog::Path path={};
    if(!internal_alias())return 11;
#ifdef ZX_CATALOG_TEST_PARTIAL
    const int expected=447151;
    struct statfs fs={};
    if(!path.make("ZXStream-V7r4D9",true)||statfs(path.catalog,&fs)||
       fs.f_type!=0x65735546||!(fs.f_flags&1))return 11;
#else
    const int expected=9943;
    if(!path.make("ZXStream-T8c5L2",true))return 11;
#endif
    struct stat first={},last={};
    if(lstat(path.name,&first)||!S_ISREG(first.st_mode)||first.st_nlink!=1||
       first.st_size!=expected)return 12;
    auto client=store.GetMediaStoreClient();
    if(!client||client->Connect()!=0)return 13;
    unsigned id=0,revision=0;
    int pre=client->GetIdByFilePath(path.catalog,id);
    std::printf("CATALOG_PRE status=%d known=%d\n",pre,sony_catalog::valid(id));
    if(pre!=0||id!=0||client->GetRevision(revision)!=0){
        client->Disconnect();return 14;
    }
    std::string file(path.catalog);
    const int status=scanner.ScanFile(nullptr,file,pst::mediascanner::Default);
    std::printf("CATALOG_REQUEST status=%d\n",status);
    sony_catalog::Entry entry={};
    bool ok=status==0&&sony_catalog::resolve(*client,path.catalog,entry,[](){
        return usleep(180000)==0;
    },28);
    client->Disconnect();
    if(!ok||lstat(path.name,&last)||first.st_dev!=last.st_dev||first.st_ino!=last.st_ino||
       first.st_size!=last.st_size||first.st_mtime!=last.st_mtime)return 15;
    std::printf("CATALOG_INDEXED entry=%u revision_changed=%d\n",entry.id,revision!=entry.revision);
    return 0;
}
#endif

static int check_client(){
    auto &store=pst::services::mediastore::MediaStoreService::GetInstance();
    std::puts("CATALOG_STORE_READY");
    auto scanner=store.GetMediaScanner();
    if(!scanner||scanner.use_count()<1)return 5;
    std::puts("CATALOG_SCANNER_READY");
    std::weak_ptr<pst::services::mediascanner::MediaScanner> witness(scanner);
#ifdef ZX_CATALOG_TEST_SCAN
    int status=scan_fixture(store,*scanner);
#elif defined(ZX_CATALOG_TEST_INDEXER)
    int status=sony_catalog::run(store,*scanner);
#endif
    scanner.reset();
    if(!witness.expired())return 6;
    std::puts("CATALOG_SCANNER_RELEASED");
#ifdef ZX_CATALOG_TEST_LOOKUP
    return lookup_test_track(store);
#elif defined(ZX_CATALOG_TEST_SCAN) || defined(ZX_CATALOG_TEST_INDEXER)
    return status;
#else
    return 0;
#endif
}
static std::atomic<int> result{-1};
static void *client_worker(void *){
    result.store(check_client(),std::memory_order_release);
    return nullptr;
}
int main(int argc,char **){
    if(argc!=1)return 2;
#ifdef ZX_CATALOG_TEST_INDEXER
    if(!sony_catalog::channel())return 20;
#endif
    const struct rlimit no_core={0,0};
    if(setrlimit(RLIMIT_CORE,&no_core)!=0)return 3;
    std::setvbuf(stdout,nullptr,_IONBF,0);
    std::puts("CATALOG_START");
    auto &framework=pst::core::Framework::GetReference();
    // Start() alone opens the driver but never registers this process
    // for replies. Use the framework's application client lifecycle.
    // No home UI, global MediaStoreService::Terminate or scan requests.
    if(framework.StartForApplication([]{},true)!=0)return 4;
    std::puts("CATALOG_FRAMEWORK_READY");
    // Keep the event queue responsive while the service replies.
    pthread_t client;
    if(pthread_create(&client,nullptr,client_worker,nullptr)!=0){
        framework.StopForApplication();
        return 7;
    }
    while(result.load(std::memory_order_acquire)<0){
        framework.Pump(false);
        usleep(10000);
    }
    if(pthread_join(client,nullptr)!=0)return 8;
    const int status=result.load(std::memory_order_acquire);
    std::puts("CATALOG_STOPPING");
    framework.StopForApplication();
    if(status==0)std::puts("CATALOG_CLIENT_RELEASED");
    return status;
}
