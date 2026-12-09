#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define MINIMP3_IMPLEMENTATION
#define MINIMP3_ONLY_MP3
#include "vendor/minimp3.h"
#include "mp3_seek.h"
int main(void){
 unsigned char head[65536]={0};unsigned char h[4]={0xff,0xfb,0x90,0};
 unsigned frame=417;for(unsigned p=0;p+4<sizeof(head);p+=frame)memcpy(head+p,h,4);
 struct mp3_seek_index index;uint64_t offset,samples;
 assert(mp3_seek_index(&index,head,sizeof(head),10,3200010));
 assert(mp3_seek_plan(&index,150000,&offset,&samples));assert(offset>2300000&&offset<2400010);assert(samples<150u*44100&&samples>149u*44100);
 memcpy(head+36,"Xing",4);head[43]=7; /* frames, bytes and TOC */
 head[44]=0;head[45]=0;head[46]=0x1d;head[47]=0xe8; /* 7656 frames */
 head[48]=0;head[49]=0x30;head[50]=0xd4;head[51]=0x00; /* 3200000 bytes */
 for(unsigned k=0;k<100;k++)head[52+k]=(unsigned char)(k*256/100);
 assert(mp3_seek_index(&index,head,sizeof(head),10,3200010));assert(index.toc_valid);
 assert(mp3_seek_plan(&index,150000,&offset,&samples));assert(offset>2300000&&offset<2500000);
 head[100]=0;assert(!mp3_seek_index(&index,head,sizeof(head),10,3200010)); /* corrupt VBR index */
 assert(!mp3_seek_index(&index,head,3,0,100));
 puts("MP3 CBR/Xing offset, preroll and malformed-index checks: PASS");return 0;
}
