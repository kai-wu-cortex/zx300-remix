"""A maximum allocation must fit without moving another thread's pinned data."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]

class PinnedAllocationTests(unittest.TestCase):
    def test_maximum_respects_pinned_barriers(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            fw = ROOT / 'sources/astrapod/firmware'
            for name in ('buflib.h', 'buflib_mempool.h'):
                shutil.copy(fw / 'include' / name, p / name)
            (p/'config.h').write_text('#define CONFIG_BUFLIB_BACKEND 1\n#define BUFLIB_BACKEND_MEMPOOL 1\n')
            for name in ('string-extra.h', 'debug.h'):
                (p/name).write_text('')
            (p/'panic.h').write_text('void panicf(const char *, ...) __attribute__((noreturn));\n')
            (p/'system.h').write_text(r'''
#pragma once
#include <stdint.h>
#include <stddef.h>
#define ALIGN_DOWN(x,a) ((__typeof__(x))((uintptr_t)(x)&~((uintptr_t)(a)-1)))
#define ALIGN_UP(x,a) ((__typeof__(x))(((uintptr_t)(x)+(a)-1)&~((uintptr_t)(a)-1)))
#define ALIGN_BUFFER(p,n,a) do {uintptr_t q=(uintptr_t)ALIGN_UP(p,a); n-=q-(uintptr_t)p; p=(void*)q; n=ALIGN_DOWN(n,a);} while(0)
#define IS_ALIGNED(x,a) (!((uintptr_t)(x)&((a)-1)))
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
#define alignof(x) __alignof__(x)
''')
            (p/'test.c').write_text(r'''
#include <assert.h>
#include <stdlib.h>
#include <stdarg.h>
#include <stdio.h>
#include "buflib.h"
void panicf(const char *fmt, ...) { va_list ap;va_start(ap,fmt);vfprintf(stderr,fmt,ap);va_end(ap);abort(); }
int main(void) {
    static union buflib_data pool[16384]; struct buflib_context ctx;
    buflib_init(&ctx,pool,sizeof(pool));
    int a=buflib_alloc(&ctx,12288), pin=buflib_alloc(&ctx,8192);
    int b=buflib_alloc(&ctx,12288), fixed=buflib_alloc_ex(&ctx,8192,&buflib_ops_locked);
    size_t size; int tail=buflib_alloc_maximum(&ctx,&size,&buflib_ops_locked);
    assert(a>0 && pin>0 && b>0 && fixed>0 && tail>0);
    void *held=buflib_get_data_pinned(&ctx,pin); memset(held,0x5a,8192);
    buflib_free(&ctx,a); buflib_free(&ctx,b);
    int maximum=buflib_alloc_maximum(&ctx,&size,NULL);
    assert(maximum>0 && size==12288);
    assert(buflib_get_data(&ctx,pin)==held);
    for(int i=0;i<8192;i++) assert(((unsigned char*)held)[i]==0x5a);
    buflib_put_data_pinned(&ctx,held);
    return 0;
}
''')
            subprocess.run(['cc','-std=gnu11','-fsanitize=address,undefined','-g',
                '-I'+str(p), str(p/'test.c'), str(fw/'buflib_mempool.c'), '-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)

if __name__ == '__main__': unittest.main()
