/* SPDX-License-Identifier: MIT. Run in a writable scratch directory. */
#define _GNU_SOURCE
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <direct.h>
#define mkdir(path,mode) _mkdir(path)
#define O_NONBLOCK O_BINARY
#define O_NOFOLLOW 0
#define O_CLOEXEC 0
#endif
#define NCACHE "test-media-files"
static bool native_id(const char *id){
    size_t n=strlen(id);return n&&n<=18&&strspn(id,"0123456789")==n;
}
#include "cache_media_files.h"
#include "test_artwork_fixture.h"
static void write_fixture(const char *name,const char *data,size_t length){
    FILE *f=fopen(name,"wb");assert(f);
    assert(fwrite(data,1,length,f)==length);assert(!fclose(f));
}
int main(void){
    assert(!mkdir(NCACHE,0700));
    const char *art=NCACHE "/42.jpg",*lrc=NCACHE "/42.lrc";
    char buf[256];
    assert(!media_cover("42")&&!media_lyrics("42",buf,sizeof(buf)));
#ifdef ZX300_RUST_LITE
    write_fixture(art,"\xff\xd8\xff\xd9",4);
    assert(!media_cover("42"));
    write_fixture(art,"\211PNG\r\n\032\n12345678IENDabcd",24);
    assert(!media_cover("42"));
#endif
    write_fixture(art,TEST_COVER_JPEG,sizeof(TEST_COVER_JPEG)-1);
    const char *song="[00:01.20]缓存歌词\r\n[00:10.50]second line\n";
    write_fixture(lrc,song,strlen(song));
    assert(media_cover("42")&&media_lyrics("42",NULL,0));
    write_fixture(NCACHE "/a42.jpg",TEST_COVER_JPEG,sizeof(TEST_COVER_JPEG)-1);
    write_fixture(NCACHE "/s42.jpg",TEST_COVER_JPEG,sizeof(TEST_COVER_JPEG)-1);
    assert(media_cover("a42")&&media_cover("s42"));
    assert(artwork_key_valid("a123456789012345678")&&artwork_key_valid("s123456789012345678"));
    assert(!artwork_key_valid("a1234567890123456789")&&!artwork_key_valid("s")&&!artwork_key_valid("0"));
    assert(!media_lyrics("s42",NULL,0)&&!media_cover("as42")&&!media_cover("a../42"));
    assert(!unlink(NCACHE "/a42.jpg")&&!unlink(NCACHE "/s42.jpg"));
    assert(media_lyrics("42",buf,sizeof(buf))&&!strcmp(buf,song));
    assert(!media_lyrics("42",buf,4)&&!*buf);
    assert(!media_cover("../42")&&!media_lyrics("../42",NULL,0));
    write_fixture(art,TEST_COVER_PNG,sizeof(TEST_COVER_PNG)-1);
    assert(media_cover("42"));
    write_fixture(art,"\xff\xd8_incomplete",13);
    assert(!media_cover("42"));
    write_fixture(lrc,"",0);assert(!media_lyrics("42",NULL,0));
    write_fixture(lrc,"\t \r\n",4);assert(!media_lyrics("42",NULL,0));
    write_fixture(lrc,"one\0two",7);assert(!media_lyrics("42",NULL,0));
    static char full[64000];memset(full,'A',sizeof(full));
    write_fixture(lrc,full,sizeof(full)-1);assert(media_lyrics("42",NULL,0));
    write_fixture(lrc,full,sizeof(full));assert(!media_lyrics("42",NULL,0));
    assert(!unlink(art)&&!unlink(lrc));
#ifndef _WIN32
    assert(!symlink("missing",art)&&!symlink("missing",lrc));
    assert(!media_cover("42")&&!media_lyrics("42",NULL,0));
    assert(!unlink(art)&&!unlink(lrc));
#endif
    assert(!rmdir(NCACHE));
    puts("Cache files: JPEG/PNG edges, local UTF-8 LRC, invalid IDs, blank, truncated and oversize files passed.");
    return 0;
}
