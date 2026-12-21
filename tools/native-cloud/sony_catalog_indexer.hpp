// SPDX-License-Identifier: MIT. Runs in the isolated ARM application client.
// Only index a generated read-only FUSE file on the launcher's private channel.
#ifndef ZX_SONY_CATALOG_INDEXER_HPP
#define ZX_SONY_CATALOG_INDEXER_HPP
#include <sys/socket.h>
#include <poll.h>
#include <mntent.h>
#include "sony_catalog_channel.h"
namespace sony_catalog {
static sc_request request={};
static bool channel(){
    int type=0;
    socklen_t len=sizeof(type);
    if(getsockopt(3,SOL_SOCKET,SO_TYPE,&type,&len)||type!=SOCK_SEQPACKET)return false;
    struct ucred peer={};
    len=sizeof(peer);
    if(getsockopt(3,SOL_SOCKET,SO_PEERCRED,&peer,&len)||peer.uid||peer.pid!=getppid()||peer.pid<=1)return false;
    return recv(3,&request,sizeof(request),MSG_TRUNC|MSG_DONTWAIT)==sizeof(request)&&
           sc_request_ok(&request,sc_clock());
}
static bool connected(int delay){
    pollfd p={3,POLLIN,0};
    return poll(&p,1,delay)==0&&sc_request_ok(&request,sc_clock());
}
static bool mount_ok(const Path &p){
    FILE *mounts=setmntent("/proc/self/mounts","r");
    if(!mounts)return false;
    bool ok=false;
    const char *slash=std::strrchr(p.name,'/');
    for(auto *m=getmntent(mounts);m;m=getmntent(mounts)){
        if(!slash||std::strlen(m->mnt_dir)!=size_t(slash-p.name)||
           std::memcmp(m->mnt_dir,p.name,slash-p.name))continue;
        ok=!std::strcmp(m->mnt_fsname,"zx-sony-stream")&&!std::strcmp(m->mnt_type,"fuse")&&
           hasmntopt(m,"ro")&&hasmntopt(m,"nodev")&&hasmntopt(m,"nosuid")&&hasmntopt(m,"noexec");
        break;
    }
    endmntent(mounts);
    return ok;
}
static bool same_file(const Path &p,const struct stat &first){
    struct stat s={};
    return internal_alias()&&!lstat(p.catalog,&s)&&S_ISREG(s.st_mode)&&s.st_nlink==1&&
           !(s.st_mode&0222)&&s.st_size==static_cast<off_t>(request.bytes)&&
           s.st_dev==first.st_dev&&s.st_ino==first.st_ino;
}
static int run(pst::services::mediastore::MediaStoreService &store,
               pst::services::mediascanner::MediaScanner &scanner){
    Path path={};
    struct stat first={};
    struct statfs fs={};
    if(!connected(0)||!path.make(request.folder,request.codec==2)||!mount_ok(path)||
       statfs(path.name,&fs)||fs.f_type!=0x65735546||!(fs.f_flags&1)||
       lstat(path.name,&first)||!same_file(path,first))return 21;
    auto client=store.GetMediaStoreClient();
    if(!client||client->Connect()!=0)return 22;
    struct Disconnect {
        pst::services::mediastore::MediaStoreClient *client;
        ~Disconnect(){client->Disconnect();}
    } disconnect{client.get()};
    unsigned before=0,after=0,id=0;
    if(client->GetRevision(before)||!before||client->GetIdByFilePath(path.catalog,id)||id||
       client->GetRevision(after)||before!=after||!same_file(path,first)||!connected(0))return 23;
    if(scanner.ScanFile(nullptr,std::string(path.catalog),pst::mediascanner::Default)!=0)return 24;
    Entry accepted={};
    if(!resolve(*client,path.catalog,accepted,[](){return connected(100);},30)||
       !accepted.revision||accepted.revision==before)return 25;
    // Do not treat a successful ScanFile call as a row. Continue publishing
    // independent lookups only while the exact same file and row remain.
    do{
        if(!connected(0)||!same_file(path,first))return 26;
        sc_report row={request.ticket,sc_clock(),accepted.id,accepted.revision};
        if(send(3,&row,sizeof(row),MSG_NOSIGNAL|MSG_DONTWAIT)!=sizeof(row))return 27;
        if(!connected(110))return 0;
        Entry current={};
        if(!sample(*client,path.catalog,current)||current.id!=accepted.id||
           current.revision!=accepted.revision)return 28;
    }while(true);
}
}
#endif
