#ifndef ZX300_NATIVE_RUNTIME_H
#define ZX300_NATIVE_RUNTIME_H
/* Small bounded adapters over Win32. No CRT startup or UCRT dependency.
 * This is deliberately not a printf implementation: protocols and paths use
 * concatenation of fixed/validated strings, and fail on insufficient space. */
#include <stddef.h>

static size_t rx_strlen(const char *s) {const char *p=s;while(*p)p++;return (size_t)(p-s);}
static size_t rx_wcslen(const wchar_t *s) {const wchar_t *p=s;while(*p)p++;return (size_t)(p-s);}
static int rx_strcmp(const char *a,const char *b) {while(*a&&*a==*b){a++;b++;}return (unsigned char)*a-(unsigned char)*b;}
static int rx_strncmp(const char *a,const char *b,size_t n) {while(n&&*a&&*a==*b){a++;b++;n--;}return n?(unsigned char)*a-(unsigned char)*b:0;}
static int rx_wcscmp(const wchar_t *a,const wchar_t *b) {while(*a&&*a==*b){a++;b++;}return *a-*b;}
static char *rx_strchr(const char *s,int c) {do{if(*s==(char)c)return (char*)s;}while(*s++);return NULL;}
static void *rx_memchr(const void *p,int c,size_t n) {const unsigned char *s=p;while(n--){if(*s==(unsigned char)c)return (void*)s;s++;}return NULL;}
static void *rx_memcpy(void *dst,const void *src,size_t n) {volatile unsigned char *d=dst;const volatile unsigned char *s=src;while(n--)*d++=*s++;return dst;}
static void *rx_memset(void *dst,int c,size_t n) {volatile unsigned char *d=dst;while(n--)*d++=(unsigned char)c;return dst;}
static char *rx_strcpy(char *d,const char *s) {char *start=d;while((*d++=*s++)){}return start;}
static wchar_t *rx_wcscpy(wchar_t *d,const wchar_t *s) {wchar_t *start=d;while((*d++=*s++)){}return start;}
static char *rx_strcat(char *d,const char *s) {rx_strcpy(d+rx_strlen(d),s);return d;}
static int rx_join_a(char *out,size_t cap,const char *const *parts,size_t count) {
    size_t total=0,i,n;
    if(!cap)return -1;
    for(i=0;i<count;i++){n=rx_strlen(parts[i]);if(n>=cap-total){out[0]=0;return -1;}total+=n;}
    total=0;for(i=0;i<count;i++){n=rx_strlen(parts[i]);rx_memcpy(out+total,parts[i],n);total+=n;}out[total]=0;
    return (int)total;
}
static int rx_join_w(wchar_t *out,size_t cap,const wchar_t *const *parts,size_t count) {
    size_t total=0,i,n;
    if(!cap)return -1;
    for(i=0;i<count;i++){n=rx_wcslen(parts[i]);if(n>=cap-total){out[0]=0;return -1;}total+=n;}
    total=0;for(i=0;i<count;i++){n=rx_wcslen(parts[i]);rx_memcpy(out+total,parts[i],n*sizeof(wchar_t));total+=n;}out[total]=0;
    return (int)total;
}
static void rx_hex(char *out,const unsigned char *bytes,size_t count) {
    const char *hex="0123456789abcdef";size_t i;
    for(i=0;i<count;i++){out[2*i]=hex[bytes[i]>>4];out[2*i+1]=hex[bytes[i]&15];}out[2*count]=0;
}
static void rx_decimal_w(wchar_t out[11],unsigned value) {
    wchar_t reverse[10];size_t n=0,i;
    do{reverse[n++]=(wchar_t)(L'0'+value%10);value/=10;}while(value);
    for(i=0;i<n;i++)out[i]=reverse[n-i-1];out[n]=0;
}
#define RX_A(out,cap,...) rx_join_a(out,cap,(const char*const[]){__VA_ARGS__},sizeof((const char*const[]){__VA_ARGS__})/sizeof(char*))
#define RX_W(out,cap,...) rx_join_w(out,cap,(const wchar_t*const[]){__VA_ARGS__},sizeof((const wchar_t*const[]){__VA_ARGS__})/sizeof(wchar_t*))
#define strlen rx_strlen
#define wcslen rx_wcslen
#define strcmp rx_strcmp
#define strncmp rx_strncmp
#define wcscmp rx_wcscmp
#define strchr rx_strchr
#define memchr rx_memchr
#define memcpy rx_memcpy
#define memset rx_memset
#define strcpy rx_strcpy
#define wcscpy rx_wcscpy
#define strcat rx_strcat
#define malloc(n) HeapAlloc(GetProcessHeap(),0,(n))
#define free(p) HeapFree(GetProcessHeap(),0,(p))
#endif
