/* SPDX-License-Identifier: GPL-2.0-or-later
 * Read-only scanout sampling: count changed displayed images, not draw calls. */
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
static uint64_t us(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000+t.tv_nsec/1000;}
int main(int argc,char **argv){
 int fd=open("/dev/graphics/fb0",O_RDONLY);struct fb_var_screeninfo v;struct fb_fix_screeninfo f;
 if((argc!=2 && argc!=3)||fd<0||ioctl(fd,FBIOGET_VSCREENINFO,&v)||ioctl(fd,FBIOGET_FSCREENINFO,&f))return 2;
 if(v.xres!=480||v.yres!=800||v.bits_per_pixel!=32)return 2;
 unsigned char *p=mmap(NULL,f.smem_len,PROT_READ,MAP_SHARED,fd,0);if(p==MAP_FAILED)return 2;
 FILE *out=fopen(argv[1],"w");if(!out)return 2;
 unsigned seconds=argc==3?atoi(argv[2]):8; if(seconds<1||seconds>60)return 2;
 uint64_t end=us()+(uint64_t)seconds*1000000;uint32_t last=0;int have=0;unsigned samples=0;uint64_t max_read=0,total_read=0;fprintf(out,"time_us,yoffset,hash\n");
 while(us()<end){
  if(ioctl(fd,FBIOGET_VSCREENINFO,&v))return 2;
  size_t off=v.yoffset*f.line_length+v.xoffset*4;if(off+800*f.line_length>f.smem_len)return 2;
  uint64_t read_start=us();
  uint32_t hash=2166136261u;
  for(int y=80;y<800;y+=64)for(int x=16;x<480;x+=32){hash^=*(volatile uint32_t *)(p+off+y*f.line_length+x*4);hash*=16777619u;}
  uint64_t cost=us()-read_start;total_read+=cost;if(cost>max_read)max_read=cost;samples++;
  if(!have||hash!=last){fprintf(out,"%llu,%u,%u\n",(unsigned long long)us(),v.yoffset,hash);last=hash;have=1;}
  usleep(2000);
 }
 fprintf(stderr,"samples=%u avg_hash_us=%llu max_hash_us=%llu\n",samples,(unsigned long long)(total_read/(samples?samples:1)),(unsigned long long)max_read);
 fclose(out);munmap(p,f.smem_len);close(fd);return 0;
}
