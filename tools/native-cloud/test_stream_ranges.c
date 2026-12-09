/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdio.h>
#include "stream_ranges.h"
int main(int argc,char**argv){
 assert(argc==2);struct stream_ranges m;
 assert(!ranges_init(&m,0));assert(!ranges_init(&m,(uint64_t)CLOUD_AUDIO_MAX+1));
 unsigned b=STREAM_BLOCK;assert(ranges_init(&m,4*b+17));
 ranges_mark(&m,0,b-1);assert(ranges_end(&m,0)==0);
 ranges_mark(&m,0,b);assert(ranges_end(&m,0)==b);
 ranges_mark(&m,3*b,4*b+17);assert(ranges_end(&m,3*b+7)==4*b+17);
 assert(ranges_end(&m,b+7)==b+7); /* holes are never readable */
 assert(ranges_next(&m,2*b)==2*b);assert(ranges_next(&m,4*b)==b);
 assert(ranges_save(argv[1],&m));struct stream_ranges copy;
 assert(ranges_load(argv[1],m.total,&copy)==1);assert(ranges_end(&copy,0)==b);
 assert(ranges_load(argv[1],m.total+1,&copy)==-1);
 assert(ranges_request(argv[1],m.total,2*b+9));assert(ranges_requested(argv[1],m.total)==2*b);
 assert(ranges_request(argv[1],m.total,b+5));assert(ranges_requested(argv[1],m.total)==b);
 assert(!ranges_request(argv[1],m.total,m.total));
 ranges_mark(&m,b,3*b);assert(ranges_end(&m,0)==m.total);assert(ranges_next(&m,0)==m.total);
 assert(ranges_save(argv[1],&m));assert(ranges_load(argv[1],m.total,&copy)==1);assert(ranges_end(&copy,0)==m.total);
 puts("range holes, latest demand, reuse, bounds, atomic publication: PASS");return 0;
}
