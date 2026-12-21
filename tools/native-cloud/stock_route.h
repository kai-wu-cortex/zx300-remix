/* SPDX-License-Identifier: MIT. Only the verified stock-aware child accepts
 * these two wired arguments. An older child rejects them before opening PCM. */
#ifndef ZX_STOCK_ROUTE_H
#define ZX_STOCK_ROUTE_H
#include <stdbool.h>
#include <string.h>
enum stock_decoder { STOCK_NONE, STOCK_PENDING, STOCK_MP3, STOCK_FLAC, STOCK_MISSING };
/* Wait for a published prefix before probing magic. A sparse file may
 * already look full sized, and a short complete track needn't reach 16 KiB. */
static inline bool stock_prefix_ready(unsigned long received,int progress){
 return received>=16384||(progress==1&&received>=4);
}
static inline const char *stock_route(bool expect_wired,const char *actual){
 if(!actual)return NULL;
 if(expect_wired){
  if(!strcmp(actual,"wired"))return "stock-wired";
  if(!strcmp(actual,"balanced"))return "stock-balanced";
 }else if(!strcmp(actual,"sony-bluetooth")||!strcmp(actual,"pan-bluetooth"))return actual;
 return NULL;
}
static inline enum stock_decoder stock_event(enum stock_decoder old,bool mp3,bool flac,bool unavailable){
 if(old==STOCK_NONE||old==STOCK_MISSING)return old;
 if(unavailable||(mp3&&flac)||(old==STOCK_MP3&&flac)||(old==STOCK_FLAC&&mp3))return STOCK_MISSING;
 if(mp3)return STOCK_MP3;
 if(flac)return STOCK_FLAC;
 return old;
}
/* Match the input rates validated by the two firmware codec bridges. */
static inline unsigned stock_frame_rate(enum stock_decoder codec,double hz){
 if(!(hz>=8000&&hz<=192000)||hz!=(unsigned)hz)return 0;
 if(codec==STOCK_FLAC)return (unsigned)hz;
 if(codec==STOCK_MP3)switch((unsigned)hz){
  case 8000:case 11025:case 12000:case 16000:case 22050:case 24000:
  case 32000:case 44100:case 48000:return (unsigned)hz;
 }
 return 0;
}
static inline const char *stock_label(enum stock_decoder state){
 switch(state){
  case STOCK_MP3:return "mp3";
  case STOCK_FLAC:return "flac";
  case STOCK_PENDING:return "pending";
  case STOCK_MISSING:return "unavailable";
  default:return "";
 }
}
#endif
