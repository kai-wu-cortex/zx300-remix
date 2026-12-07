/* SPDX-License-Identifier: GPL-2.0-or-later
 * Bounded, offscreen by default. --window needs exclusive fbdev ownership.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/ioctl.h>
#include <linux/fb.h>
#include "zx300-gpu.h"
#include "../sources/astrapod/apps-ipod/ui/portrait_art.h"
static int fd=-1;
static struct fb_var_screeninfo original;
static struct fb_fix_screeninfo fix;
static void *saved, *mapped;
static void restore(void) {
    zx300_gpu_close();
    if (saved) { memcpy(mapped,saved,fix.smem_len); ioctl(fd,FBIOPAN_DISPLAY,&original); }
}
static uint64_t us(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec*1000000+t.tv_nsec/1000;
}
static int cmp(const void *a,const void *b) {
    uint64_t x=*(const uint64_t *)a,y=*(const uint64_t *)b; return (x>y)-(x<y);
}
int main(int argc, char **argv) {
    bool window=argc==2 && !strcmp(argv[1],"--window");
    bool cpu=argc==2 && !strcmp(argv[1],"--cpu");
    bool software=argc==2 && !strcmp(argv[1],"--software-resample");
    uint16_t *p=malloc(480*800*2); uint64_t times[180];
    if (window || cpu) {
        fd=open("/dev/graphics/fb0",O_RDWR);
        if(fd<0 || ioctl(fd,FBIOGET_VSCREENINFO,&original) || ioctl(fd,FBIOGET_FSCREENINFO,&fix) ||
           original.xres!=480 || original.yres!=800 || original.bits_per_pixel!=32 ||
           fix.line_length!=1920 || fix.smem_len>16*1024*1024) return 3;
        mapped=mmap(NULL,fix.smem_len,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        if(mapped==MAP_FAILED || !(saved=malloc(fix.smem_len))) return 4;
        memcpy(saved,mapped,fix.smem_len); atexit(restore);
    }
    if (!p || (!cpu && !software && !zx300_gpu_init(!window))) return 1;
    for (int y=0;y<800;y++) for(int x=0;x<480;x++)
        p[y*480+x]=y<200?0xf800:y<400?0x07e0:y<600?0x001f:0xffff;
#ifdef ZX300_GPU_TEST
    if(argc==2 && !strcmp(argv[1],"--verify")) {
        uint16_t *q=malloc(480*800*2);
        unsigned char *rgba=malloc(480*800*4);
        for(int y=0;y<800;y++) for(int x=0;x<480;x++) {
            p[y*480+x]=((x%32)<<11)|((y%64)<<5)|((x+y)%32);
            q[y*480+x]=((y%32)<<11)|((x%64)<<5)|((x*3+y)%32);
        }
        int positions[]={0,60,240,479,480};
        for(int t=0;t<7;t++) {
            int edge=positions[t%5],top=56;
            bool right=t%2;
            bool ok=t==0?zx300_gpu_present(p):zx300_gpu_slide(p,q,edge,top,right,t==1);
            if(!ok || !zx300_gpu_readback(rgba)) return 6;
            unsigned errors=0;
            for(int y=0;y<800;y++) for(int x=0;x<480;x++) {
                uint16_t want=t==0?p[y*480+x]:y<top?(right?q:p)[y*480+x]:
                    x<edge?p[y*480+x+480-edge]:q[y*480+x-edge];
                unsigned char *got=rgba+((799-y)*480+x)*4;
                int r=(want>>11)&31,g=(want>>5)&63,b=want&31;
                errors+=abs(got[0]-((r<<3)|(r>>2)))>1 || abs(got[1]-((g<<2)|(g>>4)))>1 ||
                        abs(got[2]-((b<<3)|(b>>2)))>1 || got[3]!=255;
            }
            printf("pixel_case=%d edge=%d chrome_right=%d mismatches=%u\n",t,edge,right,errors);
            if(errors) return 7;
        }
        /* Exercise scene -> partial presentation and all rotating histories. */
        for (int t=0;t<12;t++) {
            int first=(t*137)%760, height=40;
            for(int i=first*480;i<(first+height)*480;i++) p[i]^=0x5a95;
            if(!zx300_gpu_present_rows(p,first,height) ||
               !zx300_gpu_present_rows(p,first,height) ||
               !zx300_gpu_readback(rgba)) return 6;
            unsigned errors=0;
            for(int y=0;y<800;y++) for(int x=0;x<480;x++) {
                int v=p[y*480+x],r=v>>11,g=(v>>5)&63,b=v&31;
                unsigned char *got=rgba+((799-y)*480+x)*4;
                errors+=abs(got[0]-((r<<3)|(r>>2)))>1 ||
                        abs(got[1]-((g<<2)|(g>>4)))>1 ||
                        abs(got[2]-((b<<3)|(b>>2)))>1 || got[3]!=255;
            }
            printf("partial_case=%d mismatches=%u\n",t,errors);
            if(errors) return 7;
        }
        free(q); free(rgba); free(p); zx300_gpu_close();return 0;
    }
#endif
    uint64_t start=us();
    uint16_t *scaled=software?calloc(480*300,2):NULL;
    for(int i=0;i<180;i++) {
        if(!software) for(int k=0;k<480*800;k++) p[k]^=1;
        uint64_t before=us();
        if(cpu) {
            uint32_t *out=mapped;
            for(int k=0;k<480*800;k++) {
                unsigned r=(p[k]>>11)&31,g=(p[k]>>5)&63,b=p[k]&31;
                out[k]=0xff000000u|(((r<<3)|(r>>2))<<16)|(((g<<2)|(g>>4))<<8)|(b<<3)|(b>>2);
            }
            struct fb_var_screeninfo pan=original; pan.xoffset=pan.yoffset=0;
            if(ioctl(fd,FBIOPAN_DISPLAY,&pan)) return 5;
        } else if(software) {
            portrait_resample(p,300,scaled,480,300,i*20,0,280*256,175*256,0,32);
        } else if(!zx300_gpu_present(p)) {zx300_gpu_close();return 2;}
        times[i]=us()-before;
    }
    uint64_t elapsed=us()-start; qsort(times,180,sizeof(*times),cmp);
    printf("mode=%s frames=180 elapsed_us=%llu fps=%.2f p50_us=%llu p95_us=%llu max_us=%llu\n",
        software?"software-resample":cpu?"cpu":window?"window":"offscreen",(unsigned long long)elapsed,180000000./elapsed,
        (unsigned long long)times[90],(unsigned long long)times[171],(unsigned long long)times[179]);
    zx300_gpu_close(); free(p); free(scaled); return 0;
}
