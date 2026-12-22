/* SPDX-License-Identifier: MIT. Read-only ID3v2/FLAC metadata and cover. */
#ifndef ZX_MUSIC_TAGS_READ_H
#define ZX_MUSIC_TAGS_READ_H
#include <sys/stat.h>
#include <fcntl.h>
#include <strings.h>
#include <unistd.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
#include "music_tags.h"
#include "artwork_file.h"

static bool tag_utf8_put(char *out,size_t cap,size_t *used,uint32_t cp){
    if(!cp||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff)||*used+4>=cap)return false;
    if(cp<0x80)out[(*used)++]=(char)cp;
    else if(cp<0x800){out[(*used)++]=(char)(0xc0|(cp>>6));out[(*used)++]=(char)(0x80|(cp&63));}
    else if(cp<0x10000){out[(*used)++]=(char)(0xe0|(cp>>12));out[(*used)++]=(char)(0x80|((cp>>6)&63));out[(*used)++]=(char)(0x80|(cp&63));}
    else{out[(*used)++]=(char)(0xf0|(cp>>18));out[(*used)++]=(char)(0x80|((cp>>12)&63));out[(*used)++]=(char)(0x80|((cp>>6)&63));out[(*used)++]=(char)(0x80|(cp&63));}
    return true;
}
/* ID3 encoding 0 is ISO-8859-1, 1/2 are UTF-16 with/without BOM, 3 is UTF-8. */
static bool tag_read_text(char *dst,size_t cap,const unsigned char *src,size_t n,int enc){
    char raw[2048];size_t used=0;
    if(enc==0){
        for(size_t i=0;i<n&&used+3<sizeof(raw);i++)if(!src[i])break;else tag_utf8_put(raw,sizeof(raw),&used,src[i]);
    }else if(enc==3){
        for(size_t i=0;i<n&&used+1<sizeof(raw);i++){if(!src[i])break;raw[used++]=(char)src[i];}
    }else{
        size_t at=0;bool be=enc==2;
        if(enc==1&&n>=2&&src[0]==0xff&&src[1]==0xfe)at=2;
        else if(enc==1&&n>=2&&src[0]==0xfe&&src[1]==0xff){at=2;be=true;}
        while(at+1<n&&used+5<sizeof(raw)){
            uint32_t cp=be?((uint32_t)src[at]<<8|src[at+1]):((uint32_t)src[at+1]<<8|src[at]);
            at+=2;if(!cp)break;
            if(cp>=0xd800&&cp<=0xdbff&&at+1<n){
                uint32_t low=be?((uint32_t)src[at]<<8|src[at+1]):((uint32_t)src[at+1]<<8|src[at]);
                if(low>=0xdc00&&low<=0xdfff){cp=0x10000+((cp-0xd800)<<10)+(low-0xdc00);at+=2;}
            }
            tag_utf8_put(raw,sizeof(raw),&used,cp);
        }
    }
    raw[used]=0;
    return tag_clean(dst,cap,raw);
}
/* One span into the validated audio descriptor. Never hold a whole APIC
 * frame or FLAC picture in RAM just to render the browser. */
struct local_picture { unsigned at,len; };
static void local_picture_take(struct local_picture *p,unsigned type,unsigned at,unsigned len){
    if(p&&len&&len<=CLOUD_ART_MAX&&(!p->len||type==3)){p->at=at;p->len=len;}
}
static void tag_read_mp3(int fd,unsigned bytes,struct song_tags *t,struct local_picture *pic){
    unsigned char h[10],buf[1024];
    unsigned size;
    if(bytes>=10&&tag_read(fd,0,h,10)&&!memcmp(h,"ID3",3)&&h[3]>=3&&h[3]<=4&&
       tag_sync(h+6,&size)&&size<=bytes-10){
        unsigned end=10+size,pos=10;
        for(int i=0;i<512&&pos+10<=end;i++){
            unsigned char f[10];
            if(!tag_read(fd,pos,f,10)||!f[0])break;
            unsigned len;
            if(h[3]==4){if(!tag_sync(f+4,&len))break;}
            else len=(unsigned)f[4]<<24|f[5]<<16|f[6]<<8|f[7];
            pos+=10;
            if(!len||len>end-pos)break;
            unsigned n=len<sizeof(buf)?len:sizeof(buf);
            if(!memcmp(f,"TIT2",4)||!memcmp(f,"TPE1",4)||!memcmp(f,"TALB",4)){
                if(n>1&&tag_read(fd,pos,buf,n)){
                    char *field=!memcmp(f,"TIT2",4)?t->title:!memcmp(f,"TPE1",4)?t->artist:t->album;
                    tag_read_text(field,sizeof(t->title),buf+1,n-1,buf[0]);
                }
            }else if(pic&&!memcmp(f,"APIC",4)&&n>=4&&tag_read(fd,pos,buf,n)){
                unsigned at=1;
                while(at<n&&buf[at])at++;
                if(at+2<n){
                    unsigned type=buf[at+1],step=(buf[0]==1||buf[0]==2)?2:1;
                    at+=2;
                    for(;at+step<=n;at+=step)if(!buf[at]&&!buf[at+step-1]){
                        at+=step;
                        local_picture_take(pic,type,pos+at,len-at);
                        break;
                    }
                }
            }
            pos+=len;
        }
    }
    if(bytes>=128&&tag_read(fd,bytes-128,buf,128)&&!memcmp(buf,"TAG",3)){
        if(!*t->title)tag_read_text(t->title,sizeof(t->title),buf+3,30,0);
        if(!*t->artist)tag_read_text(t->artist,sizeof(t->artist),buf+33,30,0);
        if(!*t->album)tag_read_text(t->album,sizeof(t->album),buf+63,30,0);
    }
}
static unsigned local_be32(const unsigned char *b){
    return (unsigned)b[0]<<24|b[1]<<16|b[2]<<8|b[3];
}
static void tag_read_flac(int fd,unsigned bytes,struct song_tags *t,struct local_picture *pic){
    unsigned char b[1024];
    unsigned pos=4;
    for(int block=0;block<512&&pos+4<=bytes;block++){
        if(!tag_read(fd,pos,b,4))return;
        unsigned kind=b[0]&127,last=b[0]&128,len=local_be32(b)&0xffffff;
        pos+=4;
        if(len>bytes-pos)return;
        unsigned end=pos+len,at=pos;
        if(kind==4&&len>=8){
            if(!tag_read(fd,at,b,4)||tag_u32le(b)>len-8)return;
            at+=4+tag_u32le(b);
            if(!tag_read(fd,at,b,4))return;
            unsigned fields=tag_u32le(b);at+=4;
            for(unsigned i=0;i<fields&&i<512&&end-at>=4;i++){
                if(!tag_read(fd,at,b,4))return;
                unsigned n=tag_u32le(b);at+=4;
                if(n>end-at)return;
                if(n>6&&n<=sizeof(b)&&tag_read(fd,at,b,n)){
                    if(!strncasecmp((char*)b,"TITLE=",6))tag_read_text(t->title,sizeof(t->title),b+6,n-6,3);
                    if(!strncasecmp((char*)b,"ALBUM=",6))tag_read_text(t->album,sizeof(t->album),b+6,n-6,3);
                    if(!strncasecmp((char*)b,"ARTIST=",7))tag_read_text(t->artist,sizeof(t->artist),b+7,n-7,3);
                }
                at+=n;
            }
        }else if(pic&&kind==6&&len>=32){
            if(!tag_read(fd,at,b,8))return;
            unsigned type=local_be32(b),mime=local_be32(b+4);
            if(mime>len-32)return;
            at+=8+mime;
            if(!tag_read(fd,at,b,4))return;
            unsigned description=local_be32(b);
            if(description>end-at-24)return;
            at+=20+description;
            if(!tag_read(fd,at,b,4))return;
            unsigned n=local_be32(b);at+=4;
            if(n<=end-at)local_picture_take(pic,type,at,n);
        }
        pos=end;
        if(last)break;
    }
}
static void tag_read_local(int fd,unsigned bytes,struct song_tags *t,struct local_picture *pic){
    memset(t,0,sizeof(*t));
    if(pic)memset(pic,0,sizeof(*pic));
    char magic[4];
    if(!tag_read(fd,0,magic,4))return;
    if(!memcmp(magic,"fLaC",4))tag_read_flac(fd,bytes,t,pic);
    else tag_read_mp3(fd,bytes,t,pic);
}
#endif
