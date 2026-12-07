/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <fcntl.h>
#include <linux/fb.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
int main(int argc,char **argv){
 if(argc!=2)return 2;
 int fd=open("/dev/graphics/fb0",O_RDONLY);struct fb_var_screeninfo v;struct fb_fix_screeninfo f;
 if(fd<0||ioctl(fd,FBIOGET_VSCREENINFO,&v)||ioctl(fd,FBIOGET_FSCREENINFO,&f))return 2;
 if(v.xres!=480||v.yres!=800||v.bits_per_pixel!=32)return 2;
 unsigned char *m=mmap(NULL,f.smem_len,PROT_READ,MAP_SHARED,fd,0);if(m==MAP_FAILED)return 2;
 size_t off=v.yoffset*f.line_length+v.xoffset*4;if(off+800*f.line_length>f.smem_len)return 2;
 FILE *out=fopen(argv[1],"wb");if(!out)return 2;
 for(int y=0;y<800;y++)if(fwrite(m+off+y*f.line_length,1,1920,out)!=1920)return 2;
 int r=fclose(out);munmap(m,f.smem_len);close(fd);return r!=0;
}
