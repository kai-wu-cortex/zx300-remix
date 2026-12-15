/* SPDX-License-Identifier: MIT
 * Source-domain measurements. Only the local UI service owns this state.
 * Levels are momentary estimates, not an integrated loudness certificate.
 */
#ifndef ZX_ANALYZER_DSP_H
#define ZX_ANALYZER_DSP_H
#include <math.h>
#include <stdint.h>
#include <string.h>
#define AZ_PI 3.14159265358979323846
enum { AZ_N=2048, AZ_BANDS=64, AZ_TICKS=800, AZ_TRACE=160 };
struct az_biquad { double b0,b1,b2,a1,a2,x,y; };
struct az_meter {
    unsigned rate,head,filled,sub,ticks;
    struct az_biquad shelf[2],hp[2];
    float wave[2][AZ_N],win[AZ_N],re[AZ_N],im[AZ_N];
    float fir[3][12],tail[2][12],peak,peaks[40],energy[40],onset[AZ_TICKS];
    double sum,prev;
    float chroma[12],bands[2][AZ_BANDS],level[2],corr,width,lufs,dbtp;
    int8_t trace[AZ_TRACE*2];
    int water[218];
    unsigned short bins[218],first[AZ_BANDS],end[AZ_BANDS];
    int key,bpm,valid;
};
static double az_filter(struct az_biquad *f,double v){
    double z=f->b0*v+f->x;
    f->x=f->b1*v-f->a1*z+f->y;
    f->y=f->b2*v-f->a2*z;
    return z;
}
static void az_init(struct az_meter *a,unsigned hz){
    memset(a,0,sizeof(*a));a->rate=hz;a->key=-1;
    /* The log grid is invariant across all frames of this stream. */
    double bin=(double)hz/AZ_N;
    for(int j=0;j<218;j++)a->bins[j]=(unsigned short)fmax(1,round(20*pow(1000.,(double)j/217)/bin));
    for(int j=0;j<AZ_BANDS;j++){
        double low=20*pow(1000.,(double)j/AZ_BANDS)/bin;
        a->first[j]=(unsigned short)fmax(1,floor(low+.5));
        a->end[j]=(unsigned short)ceil(low*pow(1000.,1./AZ_BANDS));
    }
    /* K-weighting: high shelf followed by RLB high-pass. */
    double k=tan(AZ_PI*1681.974450955533/hz),q=.7071752369554196;
    double h=pow(10.,3.999843853973347/20.),b=pow(h,.4996667741545416);
    double den=1+k/q+k*k;
    a->shelf[0]=a->shelf[1]=(struct az_biquad){
        (h+b*k/q+k*k)/den,2*(k*k-h)/den,(h-b*k/q+k*k)/den,2*(k*k-1)/den,(1-k/q+k*k)/den,0,0};
    k=tan(AZ_PI*38.13547087602444/hz);q=.5003270373238773;den=1+k/q+k*k;
    a->hp[0]=a->hp[1]=(struct az_biquad){1,-2,1,2*(k*k-1)/den,(1-k/q+k*k)/den,0,0};
    for(int i=0;i<AZ_N;i++) a->win[i]=(float)(.5-.5*cos(2*AZ_PI*i/AZ_N));
    /* Three intermediate phases of a 4x windowed-sinc peak estimator. */
    for(int p=0;p<3;p++){
        double sum=0;
        for(int i=0;i<12;i++){
            double x=i-5-.25*(p+1);
            a->fir[p][i]=(float)(sin(AZ_PI*x)/(AZ_PI*x)*(.5+.5*cos(AZ_PI*x/6)));
            sum+=a->fir[p][i];
        }
        for(int i=0;i<12;i++) a->fir[p][i]/=(float)sum;
    }
}
static void az_push(struct az_meter *a,float left,float right,int channels){
    float pair[2]={left,right};
    for(int c=0;c<2;c++){
        float v=pair[c];a->wave[c][a->head]=v;
        if(c>=channels)continue;
        double z=az_filter(&a->hp[c],az_filter(&a->shelf[c],v));
        a->sum+=z*z;
        float *t=a->tail[c];memmove(t+1,t,11*sizeof(*t));t[0]=v;
        if(fabsf(v)>a->peak)a->peak=fabsf(v);
        for(int p=0;p<3;p++){
            float y=0;for(int j=0;j<12;j++)y+=a->fir[p][j]*t[j];
            if(fabsf(y)>a->peak)a->peak=fabsf(y);
        }
    }
    a->head=(a->head+1)%AZ_N;if(a->filled<AZ_N)a->filled++;
    if(++a->sub>=(a->rate+50)/100){
        double e=a->sum/a->sub;
        a->energy[a->ticks%40]=(float)e;
        a->peaks[a->ticks%40]=a->peak;
        double env=sqrt(e);
        a->onset[a->ticks%AZ_TICKS]=(float)fmax(0,env-a->prev);
        a->prev=env;a->sum=0;a->peak=0;a->sub=0;a->ticks++;
    }
}
#ifdef ZX300_RUST_LITE
#include "rust-lite/policy.h"
static int az_tempo(const struct az_meter *a){
    return zx_rust_tempo(a->onset,AZ_TICKS,a->ticks);
}
#else
static int az_tempo(const struct az_meter *a){
    if(a->ticks<400)return 0;
    int len=a->ticks<AZ_TICKS?(int)a->ticks:AZ_TICKS;
    double best=.30;int bpm=0;
    for(int lag=30;lag<=100;lag++){
        double x=0,y=0,xy=0;
        for(int i=lag;i<len;i++){
            float u=a->onset[(a->ticks-1-i)%AZ_TICKS],v=a->onset[(a->ticks-1-i+lag)%AZ_TICKS];
            x+=u*u;y+=v*v;xy+=u*v;
        }
        if(x<1e-6||y<1e-6)continue;
        double score=xy/sqrt(x*y);
        if(score>best+.005){best=score;bpm=(int)(6000./lag+.5);}
    }
    return bpm;
}
#endif
static int az_tonality(const float *chroma){
    /* Major/minor triads with a small weight for the other scale degrees. */
    double sum=0,best=0,second=0;int key=-1,n=0;
    for(int i=0;i<12;i++)sum+=chroma[i];
    if(sum<1e-5)return -1;
    for(int i=0;i<12;i++)if(chroma[i]>.06*sum)n++;
    if(n<3)return -1;
    for(int i=0;i<24;i++){
        int minor=i>=12;
        double score=chroma[i%12]+.84*chroma[(i+(minor?3:4))%12]+.9*chroma[(i+7)%12]
                     +.23*(chroma[(i+2)%12]+chroma[(i+5)%12]+chroma[(i+(minor?8:9))%12]+chroma[(i+(minor?10:11))%12]);
        if(score>best){second=best;best=score;key=i;}
        else if(score>second)second=score;
    }
    return best>.45*sum&&best-second>.015*sum?key:-1;
}
static float az_db(float v){return 20.f*log10f(fmaxf(v,1e-6f));}
static void az_fft(struct az_meter *a,int c,int water_only){
    float *r=a->re,*im=a->im;
    for(unsigned i=0,j=0;i<AZ_N;i++){
        r[j]=a->wave[c][(a->head+i)%AZ_N]*a->win[i];im[j]=0;
        unsigned bit=AZ_N/2;
        while(j&bit){j^=bit;bit>>=1;}j^=bit;
    }
    for(int step=2;step<=AZ_N;step*=2){
        float wr=cosf((float)(2*AZ_PI/step)),wi=-sinf((float)(2*AZ_PI/step));
        for(int i=0;i<AZ_N;i+=step){
            float x=1,y=0;
            for(int j=i;j<i+step/2;j++){
                int k=j+step/2;
                float u=x*r[k]-y*im[k],v=x*im[k]+y*r[k];
                r[k]=r[j]-u;im[k]=im[j]-v;r[j]+=u;im[j]+=v;
                float t=x*wr-y*wi;y=x*wi+y*wr;x=t;
            }
        }
    }
    for(int i=0;i<=AZ_N/2;i++)r[i]=sqrtf(r[i]*r[i]+im[i]*im[i])*(4.f/AZ_N);
    for(int j=0;j<218;j++){
        int binIndex=a->bins[j];
        int db=binIndex>=AZ_N/2?-120:(int)az_db(r[binIndex]);
        if(!c||db>a->water[j])a->water[j]=db;
    }
    if(water_only)return;
    double bin=(double)a->rate/AZ_N;
    for(int i=2;i<AZ_N/2&&i*bin<2000;i++){
        if(r[i]<.001f||r[i]<r[i-1]||r[i]<=r[i+1])continue;
        double shift=.5*(r[i+1]-r[i-1])/(2*r[i]-r[i+1]-r[i-1]);
        double hz=(i+shift)*bin;if(hz<65)continue;
        int midi=(int)floor(69.5+12*log(hz/440)/log(2.));
        a->chroma[midi%12]+=r[i];
    }
    for(int j=0;j<AZ_BANDS;j++){
        int from=a->first[j],to=a->end[j];
        float top=0;
        for(int i=from;i<AZ_N/2&&(i<to||i==from);i++)if(r[i]>top)top=r[i];
        a->bands[c][j]=az_db(top);
    }
}
static void az_snapshot(struct az_meter *a){
    double l=0,r=0,lr=0,e=0;float peak=0,pk[2]={0};
    for(int i=0;i<40;i++){e+=a->energy[i];if(a->peaks[i]>peak)peak=a->peaks[i];}
    a->lufs=(float)(-.691+10*log10(fmax(e/40,1e-12)));a->dbtp=az_db(peak);
    for(unsigned i=0;i<a->filled;i++){
        float x=a->wave[0][i],y=a->wave[1][i];
        l+=x*x;r+=y*y;lr+=x*y;
        if(fabsf(x)>pk[0])pk[0]=fabsf(x);
        if(fabsf(y)>pk[1])pk[1]=fabsf(y);
    }
    a->valid=l*r>1e-12;
    a->corr=a->valid?(float)fmin(1,fmax(-1,lr/sqrt(l*r))):0;
    a->width=l+r>1e-9?(float)(100*sqrt(fmax(0,(l+r-2*lr)/(2*(l+r))))):0;
    float gain=110.f/fmaxf(.025f,pk[0]+pk[1]);
    for(int i=0;i<AZ_TRACE;i++){
        unsigned j=(a->head+AZ_N-AZ_TRACE+i)%AZ_N;
        float x=a->wave[0][j],y=a->wave[1][j];
        a->trace[2*i]=(int8_t)((y-x)*gain);a->trace[2*i+1]=(int8_t)((x+y)*gain);
    }
    for(int i=0;i<12;i++)a->chroma[i]*=.96f;
    for(int c=0;c<2;c++){a->level[c]=az_db(pk[c]);az_fft(a,c,0);}
    a->key=a->ticks>=200?az_tonality(a->chroma):-1;
    a->bpm=az_tempo(a);
}
#endif
