#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include "display-lease.h"
int main(void){struct zx_display_lease l={0};assert(!zx_display_active_at(&l,100));l.magic=ZX_DISPLAY_MAGIC;
 zx_display_set(&l,3100);assert(zx_display_active_at(&l,100));assert(!zx_display_active_at(&l,3100));assert(!zx_display_active_at(&l,3101));
 l.sequence++;assert(!zx_display_active_at(&l,200));l.sequence++;zx_display_set(&l,0);assert(!zx_display_active_at(&l,200));
 zx_display_set(&l,((uint64_t)1<<32)+3000);assert(zx_display_active_at(&l,((uint64_t)1<<32)+1));assert(!zx_display_active_at(&l,0));
 puts("lease expiry, incomplete publication, reset and 64-bit rollover: passed");return 0;}
