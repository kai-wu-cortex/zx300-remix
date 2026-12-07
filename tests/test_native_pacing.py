"""Use a virtual clock against the production EGL pacing wrapper."""
import subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class NativePacing(unittest.TestCase):
 def test_deadlines(self):
  c=r'''
#define clock_gettime fake_gettime
#include <time.h>
#ifndef TIMER_ABSTIME
#define TIMER_ABSTIME 1
#endif
int fake_sleep(clockid_t,int,const struct timespec*,struct timespec*);
#define clock_nanosleep fake_sleep
#define dlsym fake_dlsym
#define dlopen fake_dlopen
#include "SOURCE"
#include <assert.h>
static uint64_t ns=100000000000ULL,submitted[8];static int calls,sleeps,interrupt;
static unsigned swap(void*d,void*s){(void)d;(void)s;submitted[calls++]=ns;ns+=2000000;return 1;}
int fake_gettime(clockid_t c,struct timespec *t){(void)c;t->tv_sec=ns/1000000000;t->tv_nsec=ns%1000000000;return 0;}
int fake_sleep(clockid_t c,int f,const struct timespec *t,struct timespec *r){(void)c;(void)f;(void)r;if(interrupt){interrupt=0;return EINTR;}ns=(uint64_t)t->tv_sec*1000000000+t->tv_nsec;sleeps++;return 0;}
void *fake_dlsym(void*h,const char*n){(void)h;(void)n;return (void*)swap;}
void *fake_dlopen(const char*n,int f){(void)n;(void)f;return (void*)1;}
int main(void){assert(eglSwapBuffers(0,0));interrupt=1;assert(eglSwapBuffers(0,0));assert(submitted[1]-submitted[0]==16666667);assert(sleeps==1);ns+=500000000;eglSwapBuffers(0,0);assert(sleeps==1);eglSwapBuffers(0,0);assert(submitted[3]-submitted[2]==16666667);return 0;}
'''.replace('SOURCE',str(ROOT/'tools/zx300_native_pacing.c'))
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);(p/'test.c').write_text(c)
   subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(p/'test.c'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)
if __name__=='__main__':unittest.main()
