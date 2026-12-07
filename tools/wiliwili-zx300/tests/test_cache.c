#define _GNU_SOURCE
#include <assert.h>
#include <sys/stat.h>
#include <unistd.h>
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <string.h>
#include <strings.h>
#include "cJSON.h"
#define ZX_CACHE_DIR "/tmp/wili-cache-unit/clips"
#define ZX_VIDEO_DIR "/tmp/wili-cache-unit/video"
#include "../cache.h"
static void put(const char*p,const char*s){FILE*f=fopen(p,"w");assert(f);fputs(s,f);fclose(f);}
int main(void){mkdir("/tmp/wili-cache-unit",0700);mkdir(ZX_CACHE_DIR,0700);mkdir(ZX_VIDEO_DIR,0700);
 put(ZX_CACHE_DIR "/part.mkv","data");put(ZX_CACHE_DIR "/part.mkv.title","片段测试");
 put(ZX_VIDEO_DIR "/local.mp4","localdata");put(ZX_VIDEO_DIR "/empty.mp4","");put(ZX_VIDEO_DIR "/x.txt","text");symlink("/etc/passwd",ZX_VIDEO_DIR "/link.mp4");
 char*j=cache_json();assert(j);assert(cache_count==2);free(j);
 char id[64];snprintf(id,sizeof(id),"%u/0",cache_revision);assert(cache_select(id));assert(!cache_select("../0"));assert(!cache_select("0/0"));assert(!cache_select("1/0/trailing"));assert(!cache_select("1/256"));
 put(cache_items[0].path,"changed-size");assert(!cache_select(id));
 j=cache_json();free(j);assert(!cache_select(id));
 puts("Cache: local whitelist, empty/symlink exclusion, stale revision/file rejection passed");return 0;}
