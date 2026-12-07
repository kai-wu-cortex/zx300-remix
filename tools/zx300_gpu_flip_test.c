/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "zx300-gpu.h"
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
static uint16_t bg[480*800],front[200*200],back[440*728],refl[200*100];
static unsigned char rgba[480*800*4];
static int pixel(int x,int y,int r,int g,int b) {
 unsigned char *p=rgba+((799-y)*480+x)*4;
 if(abs(p[0]-r)>1 || abs(p[1]-g)>1 || abs(p[2]-b)>1) {
  printf("bad %d,%d: %u,%u,%u expected %d,%d,%d\n",x,y,p[0],p[1],p[2],r,g,b);return 1;
 }return 0;
}
int main(void) {
 for(int i=0;i<480*800;i++)bg[i]=0x001f;
 for(int x=0;x<200;x++)for(int y=0;y<200;y++)front[x*200+y]=x<100?0xf800:0x07e0;
 for(int x=0;x<440;x++)for(int y=0;y<728;y++)back[x*728+y]=x<220?0xffff:0x0000;
 for(int i=0;i<200*100;i++)refl[i]=0xf81f;
 struct zx300_gpu_image f={front,200,200,200},b={back,440,728,728},r={refl,200,100,100};
 struct zx300_gpu_edge e[2]={{100<<16,100<<16,300<<16,160<<16},{300<<16,100<<16,300<<16,160<<16}};
 if(!zx300_gpu_init(true) || !zx300_gpu_flip(bg,1,&f,&b,&r,e,false,50) || !zx300_gpu_readback(rgba))return 2;
 int errors=pixel(10,10,0,0,255)+pixel(150,150,255,0,0)+pixel(250,150,0,255,0)+pixel(150,350,255,0,255);
 e[0]=(struct zx300_gpu_edge){460<<16,72<<16,800<<16,160<<16};
 e[1]=(struct zx300_gpu_edge){20<<16,72<<16,800<<16,160<<16};
 if(!zx300_gpu_flip(bg,1,&f,&b,&r,e,true,50)||!zx300_gpu_readback(rgba))return 2;
 errors+=pixel(40,100,255,255,255)+pixel(400,100,0,0,0)+pixel(10,100,0,0,255);
 if(!zx300_gpu_present(bg)||!zx300_gpu_readback(rgba))return 2;
 errors+=pixel(150,150,0,0,255);
 zx300_gpu_close();printf("flip pixel errors=%d\n",errors);return !!errors;
}
