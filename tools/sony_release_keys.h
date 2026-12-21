/* SPDX-License-Identifier: MIT. Read-only observations of our current evdev
 * open description. Never reads events or changes EVIOCGRAB. Include after
 * launcher_keys and the normal Linux stat/poll/input headers. */
#ifndef ZX_SONY_RELEASE_KEYS_H
#define ZX_SONY_RELEASE_KEYS_H
static struct {
 int fd;
 const struct launcher_keys *keys;
 struct stat identity;
 uint32_t generation;
 bool bound;
} sr_keys={.fd=-1};
static void sr_keys_bind(int fd,const struct launcher_keys *keys){
 /* Explicit open/lost hooks distinguish reuse of the same integer/device. */
 if(sr_keys.generation<UINT32_MAX)sr_keys.generation++;
 sr_keys.fd=fd;sr_keys.keys=keys;sr_keys.bound=false;
 if(sr_keys.generation==UINT32_MAX||fd<0||!keys)return;
 if(fstat(fd,&sr_keys.identity)||!S_ISCHR(sr_keys.identity.st_mode))return;
 sr_keys.bound=true;
}
static bool sr_keys_known(void){
 if(!sr_keys.bound||sr_keys.fd<0||!sr_keys.keys||sr_keys.keys->dropped)return false;
 struct stat current;char name[128]={0};
 if(fstat(sr_keys.fd,&current)||!S_ISCHR(current.st_mode)||
    current.st_dev!=sr_keys.identity.st_dev||current.st_ino!=sr_keys.identity.st_ino||
    current.st_rdev!=sr_keys.identity.st_rdev)return false;
 struct pollfd p={sr_keys.fd,POLLIN,0};
 /* Unconsumed input may contain SYN_DROPPED. Let the normal loop drain it;
  * a diagnostic must not consume events or assume the cached keys are fresh. */
 if(poll(&p,1,0)<0||(p.revents&(POLLIN|POLLERR|POLLHUP|POLLNVAL)))return false;
 int n=ioctl(sr_keys.fd,EVIOCGNAME(sizeof(name)),name);
 return n>0&&n<(int)sizeof(name)&&!strcmp(name,"icx_key");
}
#endif
