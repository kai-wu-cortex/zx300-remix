#define _GNU_SOURCE
#include <EGL/egl.h>
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "display-lease.h"
#ifdef FAKE_EGL
static int buffer_valid;static EGLSurface draw;static EGLContext context;int window_swaps,pbuffer_swaps,pbuffer_creates;
EGLBoolean eglMakeCurrent(EGLDisplay d,EGLSurface a,EGLSurface b,EGLContext c){(void)d;(void)b;if(a==(EGLSurface)2&&!buffer_valid)return EGL_FALSE;draw=a;context=c;return EGL_TRUE;}
EGLBoolean eglSwapBuffers(EGLDisplay d,EGLSurface s){(void)d;if(s==(EGLSurface)2)pbuffer_swaps++;else window_swaps++;return EGL_TRUE;}
EGLBoolean eglQuerySurface(EGLDisplay d,EGLSurface s,EGLint n,EGLint*v){(void)d;(void)s;*v=n==EGL_CONFIG_ID?1:480;return EGL_TRUE;}
EGLBoolean eglChooseConfig(EGLDisplay d,const EGLint*a,EGLConfig*c,EGLint z,EGLint*n){(void)d;(void)a;(void)z;*c=(EGLConfig)1;*n=1;return EGL_TRUE;}
EGLSurface eglCreatePbufferSurface(EGLDisplay d,EGLConfig c,const EGLint*a){(void)d;(void)c;(void)a;pbuffer_creates++;buffer_valid=1;return (EGLSurface)2;}
EGLBoolean eglDestroySurface(EGLDisplay d,EGLSurface s){(void)d;if(s==(EGLSurface)2)buffer_valid=0;return EGL_TRUE;}
EGLBoolean eglDestroyContext(EGLDisplay d,EGLContext c){(void)d;if(context==c)context=0;return EGL_TRUE;}
EGLBoolean eglTerminate(EGLDisplay d){(void)d;buffer_valid=0;draw=0;context=0;return EGL_TRUE;}
EGLContext eglGetCurrentContext(void){return context;}
EGLSurface eglGetCurrentSurface(EGLint x){(void)x;return draw;}
#else
extern int window_swaps,pbuffer_swaps,pbuffer_creates;
int main(void){mkdir("/tmp/zx300-wiliwili",0700);struct zx_display_lease*l=zx_display_map(geteuid()==0);assert(l);memset(l,0,sizeof(*l));l->magic=ZX_DISPLAY_MAGIC;l->generation=7;
 EGLDisplay d=(EGLDisplay)1;EGLSurface s=(EGLSurface)1;EGLContext c=(EGLContext)1;
 assert(eglMakeCurrent(d,s,s,c));assert(eglSwapBuffers(d,s));assert(window_swaps==1);
 zx_display_set(l,zx_display_ms()+3000);assert(eglMakeCurrent(d,s,s,c));assert(eglGetCurrentSurface(EGL_DRAW)==(EGLSurface)2);
 for(int i=0;i<20;i++)assert(eglSwapBuffers(d,s));assert(window_swaps==1&&pbuffer_swaps==20&&pbuffer_creates==1&&l->acknowledged==7);
 l->sequence++;assert(eglMakeCurrent(d,s,s,c));assert(eglSwapBuffers(d,s));assert(window_swaps==1&&pbuffer_swaps==21);l->sequence++;
 zx_display_set(l,0);assert(eglMakeCurrent(d,s,s,c));assert(eglSwapBuffers(d,s));assert(window_swaps==2);
 assert(eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT));
 /* Repeated screen-off teardown with reused EGL display/window addresses. */
 for(int cycle=0;cycle<5;cycle++){
  zx_display_set(l,zx_display_ms()+3000);
  assert(eglMakeCurrent(d,s,s,c));assert(eglGetCurrentSurface(EGL_DRAW)==(EGLSurface)2);
  assert(eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT));assert(eglTerminate(d));assert(l->acknowledged==0);
  assert(eglMakeCurrent(d,s,s,c));assert(eglGetCurrentSurface(EGL_DRAW)==(EGLSurface)2);
  assert(eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT));assert(eglDestroySurface(d,s));
  assert(eglMakeCurrent(d,s,s,c));assert(eglGetCurrentSurface(EGL_DRAW)==(EGLSurface)2);
  assert(eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT));assert(eglDestroyContext(d,c));
  assert(eglMakeCurrent(d,s,s,c));assert(eglGetCurrentSurface(EGL_DRAW)==(EGLSurface)2);
 }
 zx_display_set(l,0);assert(eglSwapBuffers(d,s));assert(eglGetCurrentSurface(EGL_DRAW)==s);
 puts("EGL takeover, publication interruption, repeated display/surface/context recreation, and return to Sony: passed");return 0;}
#endif
