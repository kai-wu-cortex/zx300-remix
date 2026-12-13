/* SPDX-License-Identifier: MIT. Capability-authenticated local API. */
static bool native_send(int fd,const void *data,size_t len){
 const char*p=data;uint64_t deadline=now()+1500;
 while(len&&now()<deadline){ssize_t n=send(fd,p,len,MSG_NOSIGNAL);if(n>0){p+=n;len-=n;}else if(n<0&&(errno==EAGAIN||errno==EINTR)){struct pollfd f={fd,POLLOUT,0};poll(&f,1,10);}else break;}return !len;
}
static void native_reply(int fd,int code,const char*type,const void*data,size_t len){
 char h[256];int n=snprintf(h,sizeof(h),"HTTP/1.1 %d Result\r\nContent-Type: %s\r\nContent-Length: %zu\r\nCache-Control: no-store\r\nConnection: close\r\nX-Content-Type-Options: nosniff\r\n\r\n",code,type,len);
 if(native_send(fd,h,n))native_send(fd,data,len);
}
static void cloud_accept(int server,pid_t child){
 int fd=accept4(server,NULL,NULL,SOCK_CLOEXEC|SOCK_NONBLOCK);if(fd<0)return;
 char request[32768];size_t used=0,body_at=0,body_len=0;uint64_t deadline=now()+500;bool bad=false;
 while(used<sizeof(request)-1&&now()<deadline){
  struct pollfd p={fd,POLLIN,0};if(poll(&p,1,10)<=0)continue;
  ssize_t n=read(fd,request+used,sizeof(request)-1-used);if(n<=0)break;used+=n;request[used]=0;
  if(!body_at){char*end=strstr(request,"\r\n\r\n");if(end){body_at=end+4-request;
   if(body_at>4096||strcasestr(request,"Transfer-Encoding:")){bad=true;break;}
   char*cl=strcasestr(request,"\r\nContent-Length:");if(cl&&cl<end){char*tail;unsigned long len=strtoul(cl+17,&tail,10);if(tail==cl+17||strncmp(tail,"\r\n",2)||len>24000){bad=true;break;}body_len=len;}
  }}
  if(body_at&&used>=body_at+body_len)break;
 }
 if(bad||!body_at||used!=body_at+body_len){native_reply(fd,400,"text/plain","Bad request",11);close(fd);return;}
 request[used]=0;char method[8],path[192],version[16];int code=403;char *payload=NULL;
 if(sscanf(request,"%7s %191s %15s",method,path,version)==3&&!strcmp(version,"HTTP/1.1")&&!strncmp(path,cloud_prefix,strlen(cloud_prefix))){
  char*route=path+strlen(cloud_prefix);
  if(!strcmp(method,"POST")&&!strcmp(route,"open")){
   code=409;if(!child&&access("/tmp/zx300-launch-session",F_OK)!=0&&(native.active||audio_idle())){
    native_open_account();native.active=true;native.heartbeat=now();code=202;
   }
  }else if(!strcmp(method,"GET")&&native.active&&!strncmp(route,"project-qr/",11)){
   /* Local rendering only. Never expose or mutate the sign-in QR state. */
   const char*repo=route+11,*slash=strchr(repo,'/');
   code=400;
   if(slash&&slash!=repo&&slash[1]&&!strchr(slash+1,'/')&&!strstr(repo,"..")&&
      repo[0]!='.'&&slash[1]!='.'&&strlen(repo)<=100&&
      strspn(repo,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._/")==strlen(repo)){
    char url[128],bits[57*57+1];
    snprintf(url,sizeof(url),"https://github.com/%s",repo);
    int n=native_qr_encode(url,bits,sizeof(bits));
    if(n){native_reply(fd,200,"text/plain",bits,(size_t)n*n);close(fd);return;}
   }
#ifdef ZX_WAVE
  }else if(!strcmp(method,"GET")&&native.active&&!strcmp(route,"wave-card")){
   payload=wave_card();code=payload?200:503;
#endif
#ifdef ZX_ANALYZER
  }else if(!strcmp(method,"GET")&&!strcmp(route,"analysis")&&native.active){
   payload=az_report();code=payload?200:503;
  }else if(!strcmp(method,"GET")&&!strcmp(route,"analysis-health")){
   payload=az_health();code=payload?200:503;
  }else if(!strcmp(method,"GET")&&native.active&&
           (!strcmp(route,"analysis/0")||!strcmp(route,"analysis/1")||!strcmp(route,"analysis/2"))){
   payload=az_view_report((enum az_view)(AZ_SPECTRUM+route[9]-'0'));code=payload?200:503;
#endif
  }else if(!strcmp(method,"GET")&&!strcmp(route,"status")){
   native.heartbeat=now();cJSON*j=native_state();payload=cJSON_PrintUnformatted(j);cJSON_Delete(j);code=200;
  }else if(!strcmp(method,"POST")&&!strcmp(route,"action")){
   cJSON*j=cJSON_Parse(request+body_at);code=j&&native_action(j)?202:409;cJSON_Delete(j);native.heartbeat=now();
  }else if(!strcmp(method,"GET")&&!strncmp(route,"art/",4)){
   char id[32];snprintf(id,sizeof(id),"%s",route+4);char*q=strchr(id,'?');if(q)*q=0;
   if(native_id(id)&&strlen(route+4)<sizeof(id)){
    char file[160];snprintf(file,sizeof(file),NCACHE "/%s.jpg",id);int art=open(file,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);struct stat st;
    if(art>=0&&fstat(art,&st)==0&&S_ISREG(st.st_mode)&&st.st_size>0&&st.st_size<=1048576){
     char*data=malloc(st.st_size);ssize_t n=data?read(art,data,st.st_size):-1;
     if(n==st.st_size){native_reply(fd,200,n>=8&&!memcmp(data,"\211PNG\r\n\032\n",8)?"image/png":"image/jpeg",data,n);free(data);close(art);close(fd);return;}free(data);
    }if(art>=0)close(art);code=404;
   }
  }
 }
 native_reply(fd,code,payload?"application/json":"text/plain",payload?payload:"",payload?strlen(payload):0);free(payload);close(fd);
}
