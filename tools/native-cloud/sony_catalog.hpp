// SPDX-License-Identifier: MIT
// Sony 2.02 catalog client. Only use inside the isolated application client.
// Never use a display title, an HTTP request path or an arbitrary filesystem
// name to choose the target of a scan.
#ifndef ZX_SONY_CATALOG_HPP
#define ZX_SONY_CATALOG_HPP
#include <cstdio>
#include <cstring>
#include <functional>
#include <memory>
#include <string>

namespace pst {
namespace core {
struct Framework {
    static Framework &GetReference();
    int StartForApplication(std::function<void()>,bool);
    int Pump(bool);
    void StopForApplication();
};
}
namespace mediascanner { enum language_t : unsigned { Default=0 }; }
namespace services {
namespace mediascanner {
class IMediaScannerListener;
struct MediaScanner {
    int ScanFile(IMediaScannerListener *,const std::string &,pst::mediascanner::language_t);
};
}
namespace mediastore {
struct MediaStoreClient {
    ~MediaStoreClient();
    int Connect();
    void Disconnect();
    int GetRevision(unsigned &);
    int GetIdByFilePath(const char *,unsigned &);
};
struct MediaStoreService {
    static MediaStoreService &GetInstance();
    std::shared_ptr<mediascanner::MediaScanner> GetMediaScanner();
    std::unique_ptr<MediaStoreClient> GetMediaStoreClient();
};
}
}
}

namespace sony_catalog {
struct Entry {
    unsigned revision,id;
};
inline bool valid(unsigned id){return id!=0 && id!=~0u;}
inline bool folder(const char *name){
    return name && std::strlen(name)==15 && !std::strncmp(name,"ZXStream-",9) &&
        std::strspn(name+9,"0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")==6;
}
struct Path {
    char name[48];
    char catalog[64];
    bool make(const char *dir,bool flac){
        name[0]=catalog[0]=0;
        if(!folder(dir))return false;
        int n=std::snprintf(name,sizeof(name),"/contents/MUSIC/%s/track.%s",dir,flac?"flac":"mp3");
        // Sony validates the lexical prefix /data/mnt/ before resolving a
        // row. Passing the equivalent realpath returns success with ID zero.
        int m=std::snprintf(catalog,sizeof(catalog),"/data/mnt/internal/MUSIC/%s/track.%s",dir,flac?"flac":"mp3");
        return n>0&&static_cast<size_t>(n)<sizeof(name)&&m>0&&static_cast<size_t>(m)<sizeof(catalog);
    }
};
// A successful scan request only enqueues work. Check the revision before
// and after each lookup. Only two identical, separated observations own a row.
template<class Client>
bool sample(Client &client,const char *name,Entry &out){
    out={};
    unsigned id=0,before=0,after=0;
    if(!name||!*name||client.GetRevision(before)!=0||
       client.GetIdByFilePath(name,id)!=0||!valid(id)||
       client.GetRevision(after)!=0||before!=after)return false;
    out={before,id};
    return true;
}
template<class Client,class Wait>
bool resolve(Client &client,const char *name,Entry &out,Wait wait,unsigned attempts){
    out={};
    Entry last={};
    if(attempts<2||attempts>32)return false;
    for(unsigned i=0;i<attempts;++i){
        if(i&&!wait())return false;
        Entry current={};
        if(sample(client,name,current)&&current.id==last.id&&current.revision==last.revision){
            out=current;
            return true;
        }
        last=current;
    }
    return false;
}
}
#endif
