/* SPDX-License-Identifier: MIT
 * Anonymous, verified-TLS connectivity check. Discards the response body.
 */
#include <curl/curl.h>
#include <stdio.h>
#include <unistd.h>
#include <mbedtls/platform.h>
static size_t received;
static size_t discard(char *p,size_t a,size_t b,void *ctx){(void)p;(void)ctx;received+=a*b;return a*b;}
int main(void){
 /* Same seeded kernel CSPRNG policy as the native music client. Linux 3.10
  * has no getrandom(); blocking /dev/random can stall before curl's timeout. */
 if(access("/tmp/zx300-pan-r22/entropy-ready",R_OK))return 3;
 mbedtls_platform_dev_random="/dev/urandom";
 curl_global_init(CURL_GLOBAL_DEFAULT);
 CURL*c=curl_easy_init();if(!c)return 2;
 curl_easy_setopt(c,CURLOPT_URL,"https://api.bilibili.com/x/web-interface/nav");
 curl_easy_setopt(c,CURLOPT_CAINFO,"/system/vendor/rockbox-zx300/network/ca.pem");
 curl_easy_setopt(c,CURLOPT_TIMEOUT,10L);
 curl_easy_setopt(c,CURLOPT_CONNECTTIMEOUT,5L);
 curl_easy_setopt(c,CURLOPT_NOSIGNAL,1L);
 curl_easy_setopt(c,CURLOPT_IPRESOLVE,CURL_IPRESOLVE_V4);
 curl_easy_setopt(c,CURLOPT_SSL_VERIFYPEER,1L);
 curl_easy_setopt(c,CURLOPT_SSL_VERIFYHOST,2L);
 curl_easy_setopt(c,CURLOPT_USERAGENT,"wiliwili ZX300");
 curl_easy_setopt(c,CURLOPT_WRITEFUNCTION,discard);
 CURLcode code=curl_easy_perform(c);long status=0,verify=-1;
 curl_easy_getinfo(c,CURLINFO_RESPONSE_CODE,&status);
 curl_easy_getinfo(c,CURLINFO_SSL_VERIFYRESULT,&verify);
 printf("curl=%d http=%ld tls_verify=%ld bytes=%lu\n",code,status,verify,(unsigned long)received);
 curl_easy_cleanup(c);curl_global_cleanup();return code==CURLE_OK && status==200 && verify==0?0:1;
}
