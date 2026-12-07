/* SPDX-License-Identifier: MIT
 * Bounded read-only scanout thumbnails, buffered until capture completes.
 * For transition correctness; use the lighter frame probe for FPS timings. */
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#define W 80
#define H 134
#define MAX 400
struct frame {uint64_t t;uint32_t offset;uint8_t rgb[W*H*3];};
static uint64_t us(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000+t.tv_nsec/1000;}
int main(int argc,char**argv){
 if(argc!=3)return 2;
 int seconds=atoi(argv[2]);if(seconds<1||seconds>6)return 2;
 int fd=open("/dev/graphics/fb0",O_RDONLY);struct fb_var_screeninfo v;struct fb_fix_screeninfo f;
 if(fd<0||ioctl(fd,FBIOGET_VSCREENINFO,&v)||ioctl(fd,FBIOGET_FSCREENINFO,&f)||v.xres!=480||v.yres!=800||v.bits_per_pixel!=32)return 2;
 unsigned char*m=mmap(0,f.smem_len,PROT_READ,MAP_SHARED,fd,0);if(m==MAP_FAILED)return 2;
 struct frame *frames=calloc(MAX,sizeof(*frames));if(!frames)return 2;unsigned count=0;uint32_t last=0;
 uint64_t end=us()+seconds*1000000ULL,maxcost=0;
 while(us()<end&&count<MAX){
  if(ioctl(fd,FBIOGET_VSCREENINFO,&v))return 2;
  size_t off=v.yoffset*f.line_length+v.xoffset*4;if(off+800*f.line_length>f.smem_len)return 2;
  uint32_t hash=2166136261u;for(int y=32;y<750;y+=32)for(int x=16;x<480;x+=32){hash^=*(volatile uint32_t*)(m+off+y*f.line_length+x*4);hash*=16777619u;}
  if(!count||hash!=last){uint64_t start=us();struct frame*r=&frames[count++];r->t=start;r->offset=v.yoffset;
   for(int y=0;y<H;y++)for(int x=0;x<W;x++){int sy=y*6;if(sy>799)sy=799;uint32_t px=*(volatile uint32_t*)(m+off+sy*f.line_length+x*24);unsigned p=(y*W+x)*3;r->rgb[p]=(px>>16)&255;r->rgb[p+1]=(px>>8)&255;r->rgb[p+2]=px&255;}
   uint64_t cost=us()-start;if(cost>maxcost)maxcost=cost;last=hash;
  }usleep(2000);
 }
 FILE*out=fopen(argv[1],"wb");if(!out)return 2;uint32_t header[3]={W,H,count};fwrite(header,sizeof(header),1,out);
 for(unsigned i=0;i<count;i++){fwrite(&frames[i].t,8,1,out);fwrite(&frames[i].offset,4,1,out);fwrite(frames[i].rgb,W*H*3,1,out);}
 int error=ferror(out)||fclose(out);fprintf(stderr,"frames=%u max_thumbnail_us=%llu\n",count,(unsigned long long)maxcost);free(frames);munmap(m,f.smem_len);close(fd);return error?2:0;
}
