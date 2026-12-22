/* SPDX-License-Identifier: MIT. Disk-backed range availability, never file size.
 * One downloader publishes the bitmap; one decoder publishes latest demand.
 * Fixed 1 KiB bitmap covers the 512 MiB limit. Only flushed full blocks count. */
#ifndef ZX_STREAM_RANGES_H
#define ZX_STREAM_RANGES_H
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include "quality.h"
#define STREAM_BLOCK 65536u
/* Reuse the publication snapshot while a complete decode window is in RAM.
 * Never carry it through a seek, an underrun or the last short read. */
static inline int mp3_need_refresh(uint64_t now_ms,uint64_t last_ms,size_t buffered,int seek,int waiting){
 return seek||waiting||buffered<16384||now_ms-last_ms>=250;
}
/* Hysteresis only after a real underrun. Count consecutive flushed bytes
 * from the decoder cursor, never the sparse file size or a distant island. */
static inline int mp3_lead_ready(uint64_t pos,uint64_t end,uint64_t total,int refill,unsigned kbps){
 if(end<pos||end>total)return 0;
 if(end==total)return 1;
 uint64_t lead=kbps?8192:16384;
 if(refill){
  lead=(uint64_t)kbps*375; /* three seconds at the last decoded bitrate */
  if(lead<STREAM_BLOCK)lead=STREAM_BLOCK;
  if(lead>2*STREAM_BLOCK)lead=2*STREAM_BLOCK;
 }
 return end-pos>=lead;
}
#define STREAM_RANGE_MAGIC 0x3152585au
struct stream_ranges {uint32_t magic,total;unsigned char bits[CLOUD_AUDIO_MAX/STREAM_BLOCK/8];};
static inline int ranges_init(struct stream_ranges*m,uint64_t total){
 if(!total||total>CLOUD_AUDIO_MAX)return 0;memset(m,0,sizeof(*m));m->magic=STREAM_RANGE_MAGIC;m->total=(uint32_t)total;return 1;
}
static inline int ranges_has(const struct stream_ranges*m,uint64_t pos){
 if(pos>=m->total)return 0;unsigned b=(unsigned)(pos/STREAM_BLOCK);return !!(m->bits[b/8]&(1u<<(b%8)));
}
static inline uint64_t ranges_end(const struct stream_ranges*m,uint64_t pos){
 if(pos>=m->total||m->total>CLOUD_AUDIO_MAX||!ranges_has(m,pos))return pos;
 unsigned block=(unsigned)(pos/STREAM_BLOCK),limit=(m->total+STREAM_BLOCK-1)/STREAM_BLOCK;
 unsigned byte=block/8;
 /* Ignore holes before the cursor, never after. Scan complete words with
  * memcpy (possibly unaligned), then at most one byte bit by bit. Comparing
  * all-ones words is independent of host byte order. */
 unsigned char mask=(unsigned char)(255u<<(block%8));
 if((m->bits[byte]&mask)==mask){
  ++byte;
  while(byte+32<=limit/8){
   uint64_t words[4];memcpy(words,m->bits+byte,sizeof(words));
   if((words[0]&words[1]&words[2]&words[3])!=UINT64_MAX)break;
   byte+=32;
  }
  while(byte+8<=limit/8){
   uint64_t word;memcpy(&word,m->bits+byte,sizeof(word));
   if(word!=UINT64_MAX)break;
   byte+=8;
  }
  while(byte<limit/8&&m->bits[byte]==255)++byte;
  block=byte*8;
 }
 while(block<limit&&(m->bits[block/8]&(1u<<(block%8))))++block;
 return block>=limit?m->total:(uint64_t)block*STREAM_BLOCK;
}
static inline void ranges_mark(struct stream_ranges*m,uint64_t start,uint64_t end){
 if(start> end||end>m->total)return;
 for(uint64_t p=(start+STREAM_BLOCK-1)/STREAM_BLOCK*STREAM_BLOCK;p<end;p+=STREAM_BLOCK){
  uint64_t e=p+STREAM_BLOCK;if(e>m->total)e=m->total;if(e>end)break;
  unsigned b=(unsigned)(p/STREAM_BLOCK);m->bits[b/8]|=(unsigned char)(1u<<(b%8));
 }
}
static inline uint64_t ranges_next(const struct stream_ranges*m,uint64_t cursor){
 cursor=cursor/STREAM_BLOCK*STREAM_BLOCK;
 if(cursor>=m->total)cursor=0;
 uint64_t next=ranges_end(m,cursor);
 return next==m->total&&cursor?ranges_end(m,0):next;
}
/* Keep Windows host tests on the same publication protocol. Device writes use
 * O_NOFOLLOW and atomic rename; no URLs, account data or keys in these files. */
#ifdef _WIN32
#include <windows.h>
static inline FILE*ranges_file(const char*p,const char*mode){return fopen(p,mode);}
static inline int ranges_replace(const char*src,const char*dst){return MoveFileExA(src,dst,MOVEFILE_REPLACE_EXISTING)!=0;}
#else
#include <fcntl.h>
#include <unistd.h>
static inline FILE*ranges_file(const char*p,const char*mode){
 int fd=open(p,(*mode=='w'?O_WRONLY|O_CREAT|O_TRUNC:O_RDONLY)|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0)return NULL;
 FILE*f=fdopen(fd,mode);if(!f)close(fd);return f;
}
static inline int ranges_replace(const char*src,const char*dst){return rename(src,dst)==0;}
#endif
static inline int ranges_write(const char*path,const char*suffix,const void*data,size_t size){
 char dest[560],tmp[568];if(snprintf(dest,sizeof(dest),"%s%s",path,suffix)>=(int)sizeof(dest))return 0;
 snprintf(tmp,sizeof(tmp),"%s.next",dest);FILE*f=ranges_file(tmp,"wb");if(!f)return 0;
 int ok=fwrite(data,1,size,f)==size;if(fclose(f))ok=0;
 if(ok&&ranges_replace(tmp,dest))return 1;remove(tmp);return 0;
}
static inline int ranges_save(const char*path,const struct stream_ranges*m){return ranges_write(path,".ranges",m,sizeof(*m));}
/* Missing map means an older sequential stream. Corrupt map must fail closed. */
static inline int ranges_load(const char*path,uint64_t total,struct stream_ranges*m){
 if(!path)return 0; /* Direct file, no stream sidecars. */
 char file[560];snprintf(file,sizeof(file),"%s.ranges",path);FILE*f=ranges_file(file,"rb");if(!f)return errno==ENOENT?0:-1;
 int ok=fread(m,1,sizeof(*m),f)==sizeof(*m)&&fgetc(f)==EOF;fclose(f);
 return ok&&m->magic==STREAM_RANGE_MAGIC&&m->total==total&&total>0&&total<=CLOUD_AUDIO_MAX?1:-1;
}
struct stream_demand {uint32_t magic,total,offset;};
static inline uint64_t ranges_requested(const char*path,uint64_t total){
 char file[560];snprintf(file,sizeof(file),"%s.request",path);FILE*f=ranges_file(file,"rb");if(!f)return total;
 struct stream_demand d;int ok=fread(&d,1,sizeof(d),f)==sizeof(d)&&fgetc(f)==EOF;fclose(f);
 return ok&&d.magic==STREAM_RANGE_MAGIC&&d.total==total&&d.offset<total?d.offset:total;
}
static inline int ranges_request(const char*path,uint64_t total,uint64_t offset){
 if(!path)return 0;
 if(!total||total>CLOUD_AUDIO_MAX||offset>=total)return 0;offset=offset/STREAM_BLOCK*STREAM_BLOCK;
 if(ranges_requested(path,total)==offset)return 1;
 struct stream_demand d={STREAM_RANGE_MAGIC,(uint32_t)total,(uint32_t)offset};return ranges_write(path,".request",&d,sizeof(d));
}
#endif
