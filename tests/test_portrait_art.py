"""Run the production sampler and camera under ASan/UBSan with portrait fixtures."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(shutil.which('cc'), 'requires a host C compiler')
class PortraitArtTests(unittest.TestCase):
    def test_sampling_crop_camera_and_animation(self):
        source = r'''
#include <assert.h>
#include <stdlib.h>
#define SONY_NWZX300 1
#include "ui/portrait_art.h"
#include "screens/covers/stock_motion.h"
/* The Classic path must not invoke the Ultra trajectory in this probe. */
struct stock_pose ultra_flow_pose(bool l, int r, struct stock_pose p, uint32_t t)
{ (void)l; (void)r; (void)p; (void)t; abort(); }
uint32_t ultra_flow_length(bool l) { (void)l; abort(); }
int ultra_flow_scroll(uint32_t t) { (void)t; abort(); }
static void rectangle(int x, int y, int w, int h) {
    struct stock_pose p;
    assert(stock_wps_pose(x,y,w,h,&p));
    struct stock_edge e[2]; stock_project(p,e);
    assert(abs((e[0].x>>16)-x)<=1);
    assert(abs((e[1].x>>16)-(x+w))<=1);
    assert(abs((e[0].top>>16)-y)<=1);
    assert(abs((e[0].bottom>>16)-(y+h))<=1);
}
int main(void) {
    uint16_t pixels[4] = {0xf800,0x07e0,0x001f,0xffff};
    assert(portrait_sample(pixels,2,2,-100,-100)==0xf800);
    assert(portrait_sample(pixels,2,2,999,999)==0xffff);
    assert(portrait_sample(pixels,2,2,128,128)==0x8410);
    /* The accelerated whole-pane loop preserves the original filter,
     * including clamping, partial sliding panes and five-bit fades. */
    uint16_t tex[17*17], scaled[43*29];
    for(int i=0;i<17*17;i++) tex[i]=(i*3571u)^0x681b;
    for(int off=-9;off<=49;off+=7) for(unsigned weight=0;weight<=32;weight+=4) {
        for(int i=0;i<43*29;i++) scaled[i]=0x469b;
        portrait_resample(tex,17,scaled,43,29,-193,61,19*256,18*256,off,weight);
        for(int y=0;y<29;y++) for(int x=0;x<43;x++) {
            uint16_t expected=0x469b;
            if(x>=off) {
                uint16_t p=portrait_sample(tex,17,17,-193+(x-off)*19*256/43,61+y*18*256/29);
                unsigned r=(((expected>>11)*(32-weight)+(p>>11)*weight)>>5);
                unsigned g0=(expected>>5)&63, g1=(p>>5)&63;
                unsigned g=(g0*(32-weight)+g1*weight)>>5;
                unsigned b=(((expected&31)*(32-weight)+(p&31)*weight)>>5);
                expected=(r<<11)|(g<<5)|b;
            }
            assert(scaled[y*43+x]==expected);
        }
    }
    for(int color=0;color<65536;color+=31) {
        for(int i=0;i<4;i++) pixels[i]=color;
        for(int xy=0;xy<256;xy++)
            assert(portrait_sample(pixels,2,2,xy,255-xy)==color);
    }
    uint32_t rgb[4]={0,0xffffff,0xff0000,0x00ffff};
    assert(portrait_sample_rgb888(rgb,2,2,128,128)==0x808080);
    assert(portrait_sample_rgb888(rgb,2,2,-1,-1)==0);
    assert(portrait_sample_rgb888(rgb,2,2,999,999)==0x00ffff);
    /* The final-sized raster retains fractional channel levels on average
     * instead of quantizing entire horizontal bands to one 565 value. */
    enum { WIDTH=480, HEIGHT=300 };
    uint32_t row[WIDTH]; uint16_t output[WIDTH];
    int errors[2][(WIDTH+2)*3]={0};
    double totals[3]={0}, expected[3]={0};
    for(int y=0;y<HEIGHT;y++) {
        int *current=errors[y&1], *next=errors[(y+1)&1];
        for(unsigned i=0;i<sizeof(errors[0])/sizeof(int);i++)next[i]=0;
        for(int x=0;x<WIDTH;x++) {
            int r=70+y/4, g=80+y/4, b=90+y/4;
            row[x]=(r<<16)|(g<<8)|b;
            expected[0]+=r; expected[1]+=g; expected[2]+=b;
        }
        portrait_diffuse_row(row,output,WIDTH,y,current,next);
        for(int x=0;x<WIDTH;x++) {
            totals[0]+=(output[x]>>11)*255.0/31;
            totals[1]+=((output[x]>>5)&63)*255.0/63;
            totals[2]+=(output[x]&31)*255.0/31;
        }
    }
    for(int c=0;c<3;c++) {
        double error=(totals[c]-expected[c])/(WIDTH*HEIGHT);
        assert(error>-0.3 && error<0.3);
    }
    const int sizes[][4]={{480,800,440,364},{320,240,254,212},{480,800,480,300},{1,1000,480,300}};
    for(unsigned n=0;n<sizeof(sizes)/sizeof(*sizes);n++) {
        const int *s=sizes[n]; struct portrait_crop c=portrait_crop_to(s[0],s[1],s[2],s[3]);
        assert(c.x>=0 && c.y>=0 && c.width>0 && c.height>0);
        assert(c.x+c.width<=s[0] && c.y+c.height<=s[1]);
        for(int y=0;y<s[3];y++) for(int x=0;x<s[2];x++) {
            assert(c.x+x*c.width/s[2]<s[0]);
            assert(c.y+y*c.height/s[3]<s[1]);
        }
    }
    for(unsigned height=128*65536; height<=800*65536; height+=32*65536) {
        unsigned previous=0;
        for(unsigned part=0;part<=100;part++) {
            uint32_t remainder;
            unsigned projected=(uint64_t)height*part/100;
            unsigned col=portrait_texel_column(projected,height,300,&remainder);
            assert(col>=previous && col<=300 && remainder<height);
            assert((uint64_t)col*height+remainder==(uint64_t)projected*300);
            previous=col;
        }
    }
    rectangle(104,94,272,272); rectangle(20,360,440,440);
    rectangle(1,1,478,798); rectangle(30,120,300,150);
    struct stock_edge e[2]; stock_project(stock_slot_base(0),e);
    assert((e[0].x>>16)>=100 && (e[1].x>>16)<=380);
    assert((e[0].top>>16)>56);
    assert((e[0].bottom>>16)<500);
    assert(abs((e[1].x-e[0].x)-(e[0].bottom-e[0].top))<65536);
    struct stock_flow f={0}; stock_init(&f,24,12,0,false);
    for(int direction=-1;direction<=1;direction+=2) {
        stock_scroll(&f,direction,1000);
        for(unsigned t=1000;t<=1000+STOCK_SCROLL_US;t+=10000) {
            struct stock_visible v[STOCK_MAX_VISIBLE]; int n=stock_sample(&f,t,v), visible=0;
            assert(n>0 && n<=STOCK_MAX_VISIBLE);
            for(int i=0;i<n;i++) {
                stock_project(v[i].pose,e);
                assert(e[0].depth>0 && e[1].depth>0);
                if(e[0].x<480*65536 && e[1].x>0) visible++;
            }
            assert(visible>0);
        }
        stock_init(&f,24,12,0,false);
    }
    struct stock_flip flip;
    stock_flip_start(&flip,STOCK_TO_BACK,stock_slot_base(0),0);
    stock_project(flip.target,e);
    assert(abs((e[0].bottom>>16)-800)<=1);
    assert(abs(abs((e[1].x-e[0].x)>>16)-440)<=1);
    assert(abs((e[0].top>>16)-ZX300_PANEL_Y)<=1);
    assert(abs(((e[0].bottom-e[0].top)>>16)-ZX300_PANEL_H)<=1);
    for(unsigned t=0;t<=flip.duration;t+=1000) {
        struct stock_pose pose=stock_flip_pose(&flip,t);
        struct stock_pose shape=stock_back_face(pose)?flip.target:flip.start;
        int half=STOCK_HALF*STOCK_ONE;
        int64_t error=(int64_t)(half+pose.height_delta)*(half+shape.width_delta)-
                      (int64_t)(half+pose.width_delta)*(half+shape.height_delta);
        assert(llabs(error)<=half+shape.width_delta);
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            (p/'test.c').write_text(source)
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',
                            '-fsanitize=address,undefined','-g',
                            '-I',str(ROOT/'sources/astrapod/apps-ipod'),
                            str(p/'test.c'),'-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)
