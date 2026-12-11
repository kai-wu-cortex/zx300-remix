/* SPDX-License-Identifier: MIT. Shared headphone/phone display-name lookup.
 * Read only; never opens pairing-key storage. */
#include <stdio.h>
#include <string.h>
#include <ctype.h>
static int headphone_address(char *s){
 s[strcspn(s,"\r\n")]=0;
 if(strlen(s)!=17)return 0;
 for(int i=0;i<17;i++){
  if(i%3==2){if(s[i]!=':')return 0;}
  else{if(!isxdigit((unsigned char)s[i]))return 0;s[i]=(char)toupper((unsigned char)s[i]);}
 }
 return 1;
}
static void headphone_label(char *out,size_t cap,const char *text){
 size_t n=strcspn(text,"\r\n");if(n>=cap)n=cap-1;
 memcpy(out,text,n);out[n]=0;
 for(size_t i=0;i<n;i++)if((unsigned char)out[i]<32||(unsigned char)out[i]==127)out[i]=' ';
}
static void headphone_name(const char *peer_path,const char *info_path,const char *scan_path,char *out,size_t cap){
 char peer[64],saved[64],line[512];out[0]=0;
 FILE *f=fopen(peer_path,"r");if(!f)return;
 int ok=fgets(peer,sizeof(peer),f)!=NULL;fclose(f);if(!ok||!headphone_address(peer))return;
 f=fopen(info_path,"r");
 if(f){
  ok=fgets(saved,sizeof(saved),f)&&headphone_address(saved)&&!strcmp(saved,peer)&&fgets(line,sizeof(line),f);
  fclose(f);if(ok){headphone_label(out,cap,line);if(*out)return;}
 }
 /* Upgrade existing selections without changing them or their pairing keys. */
 f=fopen(scan_path,"r");if(!f)return;
 while(fgets(line,sizeof(line),f)){
  if(strncmp(line,"device=",7)||strlen(line)<30)continue;
  memcpy(saved,line+7,17);saved[17]=0;
  if(headphone_address(saved)&&!strcmp(saved,peer)&&!strncmp(line+24," name=",6))headphone_label(out,cap,line+30);
 }
 fclose(f);
}
