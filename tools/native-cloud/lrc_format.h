/* SPDX-License-Identifier: MIT. Keep millisecond cues in the cloud player.
 * Export centisecond timestamps for the Walkman's local music library. */
#ifndef ZX300_LRC_FORMAT_H
#define ZX300_LRC_FORMAT_H
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define ZX_LRC_MAX 63999u

/* Consume a single leading [mm:ss], [mm:ss.xxx] or [mm:ss:xxx]. */
static inline const char *zx_lrc_tag(const char *p,unsigned *ms){
    if(*p!='[')return NULL;
    unsigned value[3]={0},digits=0;
    for(unsigned i=0;i<3;i++){
        p++;digits=0;
        while(*p>='0'&&*p<='9'){
            if(++digits>(i==0?4u:i==1?2u:3u))return NULL;
            value[i]=value[i]*10+(unsigned)(*p++-'0');
        }
        if(!digits)return NULL;
        if(i==0){if(*p!=':')return NULL;}
        else if(i==1){
            if(*p==']')break;
            if(*p!='.'&&*p!=':')return NULL;
        }else while(digits++<3)value[2]*=10;
    }
    if(*p!=']')return NULL;
    *ms=value[0]*60000+value[1]*1000+value[2];
    return p+1;
}
static inline const char *zx_lrc_start(const char *p){
    if(!strncmp(p,"\xef\xbb\xbf",3))p+=3;
    return p+strspn(p," \t");
}
/* The shortest timestamp [0:0] expands to ten bytes. Preserve leading
 * whitespace, UTF-8, metadata, bracketed lyrics and original line endings. */
static inline char *zx_lrc_two_digit(const char *text){
    if(!text||strlen(text)>ZX_LRC_MAX)return NULL;
    size_t cap=2*strlen(text)+1,used=0;
    char *out=malloc(cap);
    if(!out)return NULL;
    for(const char *p=text;*p;){
        const char *start=zx_lrc_start(p),*next;
        memcpy(out+used,p,start-p);used+=(size_t)(start-p);p=start;
        unsigned ms;
        while((next=zx_lrc_tag(p,&ms))){
            int n=snprintf(out+used,cap-used,"[%02u:%02u.%02u]",ms/60000,ms/1000%60,ms/10%100);
            if(n<0||(size_t)n>=cap-used){free(out);return NULL;}
            used+=(size_t)n;p=next;
        }
        size_t bytes=strcspn(p,"\n");
        if(p[bytes])bytes++;
        memcpy(out+used,p,bytes);used+=bytes;p+=bytes;
    }
    out[used]=0;return out;
}

struct zx_translation {unsigned ms;const char *text;size_t size;};
static inline int zx_lyric_order(const void *a,const void *b){
    const struct zx_translation *x=a,*y=b;
    if(x->ms!=y->ms)return x->ms<y->ms?-1:1;
    return (x->text>y->text)-(x->text<y->text);
}
/* The index borrows text from the API response. Match out-of-order and
 * shared time tags without scanning the entire translation for each cue.
 * NULL asks the caller to keep the complete original, including on overflow. */
static inline char *zx_lrc_bilingual(const char *lrc,const char *translated){
    if(!lrc||!*lrc||!translated||!*translated||
       strlen(lrc)>ZX_LRC_MAX||strlen(translated)>ZX_LRC_MAX)return NULL;
    size_t count=0,used=0;
    bool merged=false;
    struct zx_translation *index=malloc((strlen(translated)/5+1)*sizeof(*index));
    if(!index)return NULL;
    for(const char *p=translated;*p;){
        const char *end=p+strcspn(p,"\n"),*words=zx_lrc_start(p),*next;
        unsigned ms;
        size_t first=count;
        while((next=zx_lrc_tag(words,&ms))){
            index[count++].ms=ms;words=next;
        }
        words+=strspn(words," \t");
        p=end+(*end=='\n');
        while(end>words&&strchr("\r \t",end[-1]))end--;
        if(words==end){count=first;continue;}
        for(size_t i=first;i<count;i++){
            index[i].text=words;index[i].size=(size_t)(end-words);
        }
    }
    if(!count){free(index);return NULL;}
    qsort(index,count,sizeof(*index),zx_lyric_order);
    char *out=malloc(ZX_LRC_MAX+1);
    if(!out)goto fallback;
    for(const char *p=lrc;*p;){
        const char *end=p+strcspn(p,"\n"),*tag=zx_lrc_start(p),*next;
        if(*end)end++;
        size_t n=(size_t)(end-p);
        if(n>ZX_LRC_MAX-used)goto fallback;
        memcpy(out+used,p,n);used+=n;p=end;
        unsigned ms;
        while((next=zx_lrc_tag(tag,&ms))){
            size_t lo=0,hi=count;
            while(lo<hi){
                size_t mid=lo+(hi-lo)/2;
                if(index[mid].ms<ms)lo=mid+1;else hi=mid;
            }
            if(lo<count&&index[lo].ms==ms&&index[lo].size){
                static const char prefix[]="〔译〕";
                size_t len=(size_t)(next-tag),bytes=index[lo].size;
                bool newline=out[used-1]!='\n';
                if(newline+len+sizeof(prefix)+bytes>ZX_LRC_MAX-used)goto fallback;
                if(newline)out[used++]='\n';
                memcpy(out+used,tag,len);used+=len;
                memcpy(out+used,prefix,sizeof(prefix)-1);used+=sizeof(prefix)-1;
                memcpy(out+used,index[lo].text,bytes);used+=bytes;
                out[used++]='\n';merged=true;index[lo].size=0;
            }
            tag=next;
        }
    }
    if(merged){out[used]=0;free(index);return out;}
fallback:
    free(index);free(out);return NULL;
}
#endif
