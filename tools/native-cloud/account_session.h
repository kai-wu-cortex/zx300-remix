/* SPDX-License-Identifier: MIT
 * Keep the cookie jar in the worker's private directory. Only a local hint
 * survives an offline open; only the account endpoint can confirm a login. */
#ifndef ZX_ACCOUNT_SESSION_H
#define ZX_ACCOUNT_SESSION_H
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

struct account_session { bool saved, expired; };

/* libcurl Netscape format, including #HttpOnly_ rows. Compare only the name
 * column. Do not copy cookie values, including into status/diagnostics. */
static bool account_cookie_present(FILE *fp)
{
    static const char key[]="MUSIC_U";
    unsigned field=0, matched=0;
    for(unsigned i=0;i<65536;i++){
        int ch=fgetc(fp);
        if(ch==EOF)break;
        if(ch=='\r'||ch=='\n'){field=matched=0;continue;}
        if(ch=='\t'){field++;continue;}
        if(field==5){
            if(matched<sizeof(key)-1&&ch==key[matched])matched++;
            else matched=sizeof(key);
        }else if(field==6&&matched==sizeof(key)-1)return true;
    }
    return false;
}

static void account_result(struct account_session *s,const char *kind,bool ok,
                           const char *result,const char *error)
{
    if(!ok){
        /* The daily worker checks the current profile. Only an explicit
         * rejection of a saved login counts as expiry, never an outage. */
        if((!strcmp(kind,"account")||(s->saved&&!strcmp(kind,"daily")))&&
           strstr(error,"error=login_required"))s->expired=true;
        return;
    }
    if(!strcmp(kind,"logout")||(!strcmp(kind,"account")&&!strncmp(result,"login\t8821",10))){
        s->saved=false;s->expired=false;
    }else if((!strcmp(kind,"account")&&!strncmp(result,"account\t",8))||
             (!strcmp(kind,"login-poll")&&!strncmp(result,"login\t803",9))){
        s->saved=true;s->expired=false;
    }
}
#endif
