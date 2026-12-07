/* SPDX-License-Identifier: MIT. Reuses the same PAN service as native Cloud Music. */
#include "cJSON.h"
#define PAN_BASE "/system/vendor/rockbox-zx300/network"
#define PAN_ROOT "/tmp/zx300-pan-r22"
#define PAN_STATE "/data/rockbox-zx300/network"
static char net_op[16],net_message[96];
static unsigned net_revision;
static uint64_t net_started,net_verified;
static bool net_online;
static void net_read(const char*path,char*out,size_t size){FILE*f=fopen(path,"r");out[0]=0;if(f){size_t n=fread(out,1,size-1,f);out[n]=0;fclose(f);}}
static bool net_address(const char*s){if(strlen(s)!=17)return false;for(int i=0;i<17;i++){if(i%3==2){if(s[i]!=':')return false;}else if(!strchr("0123456789abcdefABCDEF",s[i]))return false;}return true;}
static bool net_fresh(void){return net_online&&ms()-net_verified<20000;}
static bool net_start(const char*op,const char*arg){
 if(network_child||child||prepared)return false;
 if(strcmp(op,"check")&&strcmp(op,"connect")&&strcmp(op,"scan")&&strcmp(op,"select"))return false;
 if(!strcmp(op,"select")&&!net_address(arg))return false;
 int fd=open(ROOT "/network-result",O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC,0600);if(fd<0)return false;
 network_child=fork();
 if(!network_child){
  prctl(PR_SET_PDEATHSIG,SIGTERM);setenv("ZX300_PAN_NATIVE_UI","1",1);
  dup2(fd,1);close(fd);int err=open(ROOT "/network.log",O_WRONLY|O_CREAT|O_TRUNC,0600);if(err>=0){dup2(err,2);close(err);}
  if(!strcmp(op,"check"))execl("/system/vendor/rockbox-zx300/wiliwili-network-probe","wiliwili-network-probe",NULL);
  else execl("/system/xbin/busybox","busybox","sh",PAN_BASE "/networkctl.sh",op,arg,NULL);
  _exit(127);
 }
 close(fd);if(network_child<0){network_child=0;return false;}
 snprintf(net_op,sizeof(net_op),"%s",op);net_message[0]=0;net_started=ms();net_online=false;return true;
}
static void net_poll(void){
 if(!network_child)return;int s;pid_t p=waitpid(network_child,&s,WNOHANG);
 if(p==network_child){network_child=0;net_revision++;bool ok=WIFEXITED(s)&&WEXITSTATUS(s)==0;
  if(!strcmp(net_op,"check")){net_online=ok;net_verified=ok?ms():0;if(!ok)snprintf(net_message,sizeof(net_message),"暂时无法访问哔哩哔哩，请检查手机网络共享");}
  else if(!ok)snprintf(net_message,sizeof(net_message),"蓝牙操作未完成，请确认手机可被发现并开启网络共享");
 }
 /* networkctl scan has its own radio recovery; avoid killing its children.
  * HTTPS helper has a hard timeout and no persistent service children. */
 if(network_child&&!strcmp(net_op,"check")&&ms()-net_started>15000)kill(network_child,SIGKILL);
}
static char*net_json(void){
 char state[64],phone[64],result[8192];net_read(PAN_ROOT "/status",state,sizeof(state));state[strcspn(state,"\r\n")]=0;
 net_read(PAN_STATE "/phone",phone,sizeof(phone));phone[strcspn(phone,"\r\n")]=0;
 net_read(ROOT "/network-result",result,sizeof(result));
 cJSON*j=cJSON_CreateObject();if(!j)return NULL;
 cJSON_AddBoolToObject(j,"online",net_fresh());cJSON_AddBoolToObject(j,"busy",network_child!=0);
 cJSON_AddStringToObject(j,"operation",net_op);cJSON_AddNumberToObject(j,"revision",net_revision);
 cJSON_AddStringToObject(j,"state",state);cJSON_AddStringToObject(j,"phone",net_address(phone)?phone:"");
 cJSON_AddStringToObject(j,"message",net_message);
 cJSON_AddStringToObject(j,"scan",!network_child&&!strcmp(net_op,"scan")?result:"");
 char*s=cJSON_PrintUnformatted(j);cJSON_Delete(j);return s;
}
