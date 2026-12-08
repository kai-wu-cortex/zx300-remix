/* Run in a temporary directory; no device files are used. */
#include <assert.h>
#include "headphone_name.h"
static void put(const char*p,const char*s){FILE*f=fopen(p,"w");assert(f);fputs(s,f);assert(!fclose(f));}
int main(void){
 char out[256];
 headphone_name("peer","info","scan",out,sizeof(out));assert(!*out);
 put("peer","aa:bb:cc:dd:ee:ff\n");
 put("scan","device=AA:BB:CC:DD:EE:FF name=HUAWEI FreeBuds 5\ndevice=00:11:22:33:44:55 name=Other\n");
 headphone_name("peer","info","scan",out,sizeof(out));assert(!strcmp(out,"HUAWEI FreeBuds 5"));
 put("info","AA:BB:CC:DD:EE:FF\nSaved headphones\n");remove("scan");
 headphone_name("peer","info","scan",out,sizeof(out));assert(!strcmp(out,"Saved headphones"));
 put("peer","00:11:22:33:44:55\n");headphone_name("peer","info","scan",out,sizeof(out));assert(!*out);
 put("peer","invalid\n");headphone_name("peer","info","scan",out,sizeof(out));assert(!*out);
 put("peer","aa:bb:cc:dd:ee:ff\n");put("info","AA:BB:CC:DD:EE:FF\n\n");
 put("scan","device=AA:BB:CC:DD:EE:FF name=Ear\tphones\n");
 headphone_name("peer","info","scan",out,sizeof(out));assert(!strcmp(out,"Ear phones"));
 remove("peer");remove("info");remove("scan");puts("headphone identity/name persistence passed");return 0;
}
