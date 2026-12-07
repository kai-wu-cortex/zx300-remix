/* SPDX-License-Identifier: GPL-2.0-or-later
 * Read-only 120x200 RGB snapshots for bounded animation regression capture.
 * Usage: capture-sequence output.rgb; 80 frames at 40 ms intervals. */
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
int main(int argc,char **argv) {
 if(argc!=2) return 2;
 int fd=open("/dev/graphics/fb0",O_RDONLY); struct fb_var_screeninfo v; struct fb_fix_screeninfo f;
 if(fd<0 || ioctl(fd,FBIOGET_VSCREENINFO,&v) || ioctl(fd,FBIOGET_FSCREENINFO,&f)) return 2;
 if(v.xres!=480 || v.yres!=800 || v.bits_per_pixel!=32) return 2;
 const unsigned char *mem=mmap(NULL,f.smem_len,PROT_READ,MAP_SHARED,fd,0); if(mem==MAP_FAILED)return 2;
 FILE *out=fopen(argv[1],"wb"); if(!out)return 2;
 unsigned char row[120*3]; struct timespec next;clock_gettime(CLOCK_MONOTONIC,&next);
 for(int frame=0;frame<80;frame++) {
  if(ioctl(fd,FBIOGET_VSCREENINFO,&v)) return 2;
  size_t off=v.yoffset*f.line_length+v.xoffset*4;
  if(off+800*f.line_length>f.smem_len) return 2;
  for(int y=0;y<200;y++) {
   const unsigned char *s=mem+off+y*4*f.line_length;
   for(int x=0;x<120;x++){row[x*3]=s[x*16+2];row[x*3+1]=s[x*16+1];row[x*3+2]=s[x*16];}
   if(fwrite(row,1,sizeof(row),out)!=sizeof(row))return 2;
  }
  next.tv_nsec+=40000000;if(next.tv_nsec>=1000000000){next.tv_nsec-=1000000000;next.tv_sec++;}
  clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&next,NULL);
 }
 int result=fclose(out);munmap((void*)mem,f.smem_len);close(fd);return result!=0;
}
