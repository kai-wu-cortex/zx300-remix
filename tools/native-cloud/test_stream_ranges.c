/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdio.h>
#include "stream_ranges.h"
/* Simulated 320 kbps. After the initial outage the PAN link delivers three
 * slow blocks then catches up in one burst. Compare the previous 16 KiB
 * restart rule against identical arrivals, without sleeping in the test. */
static int stalls(int hysteresis){
 unsigned pos=0, end=STREAM_BLOCK,total=12*STREAM_BLOCK;
 int waiting=0,stops=0;
 for(unsigned ms=0;ms<30000&&pos<total;ms+=10){
  if(ms==2500||ms==5000||ms==7500)end+=STREAM_BLOCK;
  if(ms==10000)end=total;
  if(!mp3_lead_ready(pos,end,total,hysteresis&&waiting,hysteresis&&pos?320:0)){
   if(!waiting)stops++;
   waiting=1;continue;
  }
  waiting=0;pos+=total-pos<400?total-pos:400;assert(pos<=end);
 }
 assert(pos==total);return stops;
}
int main(int argc,char**argv){
 assert(stalls(0)==4);assert(stalls(1)==2);
 puts("Simulated 320 kbps, same arrivals: 4 stalls -> 2");
 assert(argc==2);struct stream_ranges m;
 assert(!ranges_init(&m,0));assert(!ranges_init(&m,(uint64_t)CLOUD_AUDIO_MAX+1));
 unsigned b=STREAM_BLOCK;assert(ranges_init(&m,4*b+17));
 ranges_mark(&m,0,b-1);assert(ranges_end(&m,0)==0);
 ranges_mark(&m,0,b);assert(ranges_end(&m,0)==b);
 ranges_mark(&m,3*b,4*b+17);assert(ranges_end(&m,3*b+7)==4*b+17);
 assert(ranges_end(&m,b+7)==b+7); /* holes are never readable */
 /* First start can use one block. A stall must not restart at every block.
  * At 320 kbps allow three seconds; the lead never spans a sparse hole. */
 assert(mp3_lead_ready(0,b,m.total,0,0));
 assert(!mp3_lead_ready(0,ranges_end(&m,0),m.total,1,320));
 assert(!mp3_lead_ready(b+7,ranges_end(&m,b+7),m.total,1,128));
 assert(mp3_lead_ready(3*b+7,ranges_end(&m,3*b+7),m.total,1,320));
 assert(!mp3_lead_ready(0,119999,m.total,1,320));
 assert(mp3_lead_ready(0,120000,m.total,1,320));
 assert(mp3_lead_ready(0,b,m.total,1,128));
 assert(!mp3_lead_ready(0,16383,m.total,0,0));
 assert(mp3_lead_ready(0,8192,m.total,0,320));
 assert(!mp3_lead_ready(0,8191,m.total,0,320));
 assert(!mp3_lead_ready(100,99,m.total,1,320));
 assert(!mp3_need_refresh(1000,900,STREAM_BLOCK,0,0));
 assert(mp3_need_refresh(1150,900,STREAM_BLOCK,0,0));
 assert(mp3_need_refresh(1000,900,16383,0,0));
 assert(mp3_need_refresh(1000,900,STREAM_BLOCK,1,0));
 assert(mp3_need_refresh(1000,900,STREAM_BLOCK,0,1));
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
