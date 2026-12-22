/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdio.h>
#include "stream_ranges.h"
/* The old block-by-block readers are the oracle for partial final blocks,
 * unaligned seeks, holes and wraparound. */
static uint64_t scalar_end(const struct stream_ranges*m,uint64_t pos){
 while(pos<m->total&&ranges_has(m,pos)){
  pos=(pos/STREAM_BLOCK+1)*STREAM_BLOCK;
  if(pos>m->total)pos=m->total;
 }
 return pos;
}
static uint64_t scalar_next(const struct stream_ranges*m,uint64_t pos){
 pos=pos/STREAM_BLOCK*STREAM_BLOCK;
 for(uint64_t p=pos;p<m->total;p+=STREAM_BLOCK)if(!ranges_has(m,p))return p;
 for(uint64_t p=0;p<pos&&p<m->total;p+=STREAM_BLOCK)if(!ranges_has(m,p))return p;
 return m->total;
}
static void check_map(const struct stream_ranges*m,uint64_t pos){
 assert(ranges_end(m,pos)==scalar_end(m,pos));
 assert(ranges_next(m,pos)==scalar_next(m,pos));
}
static void check_bitmaps(void){
 struct stream_ranges m;
 for(unsigned blocks=1;blocks<=145;blocks++){
  assert(ranges_init(&m,(blocks-1)*STREAM_BLOCK+17));
  for(unsigned gap=0;gap<=blocks;gap++){
   memset(m.bits,255,sizeof(m.bits));
   if(gap<blocks)m.bits[gap/8]&=(unsigned char)~(1u<<(gap%8));
   for(unsigned b=0;b<=blocks;b++)check_map(&m,b*STREAM_BLOCK+11);
   check_map(&m,m.total);
  }
 }
 assert(ranges_init(&m,CLOUD_AUDIO_MAX));
 memset(m.bits,255,sizeof(m.bits));
 for(unsigned i=0;i<9;i++)check_map(&m,i*STREAM_BLOCK+123);
 check_map(&m,m.total-1);check_map(&m,m.total);check_map(&m,UINT64_MAX);
 m.bits[sizeof(m.bits)-1]=127;check_map(&m,0);check_map(&m,m.total-1);
 m.bits[0]=254;check_map(&m,3*STREAM_BLOCK);check_map(&m,0);
 for(unsigned gap=256;gap<CLOUD_AUDIO_MAX/STREAM_BLOCK;gap+=31){
  memset(m.bits,255,sizeof(m.bits));
  m.bits[gap/8]&=(unsigned char)~(1u<<(gap%8));
  check_map(&m,0);check_map(&m,(gap-1)*STREAM_BLOCK+4);
  check_map(&m,(gap+1)*STREAM_BLOCK+15);
  m.bits[1]=0;check_map(&m,16*STREAM_BLOCK+7);
 }
}
#ifdef ZX_BENCH_RANGES
#include <time.h>
/* Optional host-only benchmark. Vary the seek position within the first
 * quarter, consume every result and check identical totals. */
static void bench_ranges(unsigned mib,unsigned probes){
 struct stream_ranges m;assert(ranges_init(&m,mib*1024*1024));
 memset(m.bits,255,sizeof(m.bits));
 m.bits[(m.total/STREAM_BLOCK-1)/8]=127;
 uint64_t sum[2]={0,0};double ms[2];
 for(unsigned k=0;k<2;k++){
  uint32_t seed=12;clock_t start=clock();
  for(unsigned n=0;n<probes;n++){
   seed=seed*1664525u+1013904223u;
   uint64_t pos=seed%(m.total/4u);
   sum[k]+=k?ranges_end(&m,pos):scalar_end(&m,pos);
  }
  ms[k]=(clock()-start)*1000./CLOCKS_PER_SEC;
 }
 assert(sum[0]==sum[1]);
 printf("ranges_end %u MiB, %u probes: scalar %.2f ms, current %.2f ms\n",mib,probes,ms[0],ms[1]);
}
#endif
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
 check_bitmaps();
#ifdef ZX_BENCH_RANGES
 bench_ranges(8,1000000);bench_ranges(64,500000);bench_ranges(512,200000);
#endif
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
 assert(ranges_load(NULL,m.total,&copy)==0&&!ranges_request(NULL,m.total,0));
 assert(ranges_request(argv[1],m.total,2*b+9));assert(ranges_requested(argv[1],m.total)==2*b);
 assert(ranges_request(argv[1],m.total,b+5));assert(ranges_requested(argv[1],m.total)==b);
 assert(!ranges_request(argv[1],m.total,m.total));
 ranges_mark(&m,b,3*b);assert(ranges_end(&m,0)==m.total);assert(ranges_next(&m,0)==m.total);
 assert(ranges_save(argv[1],&m));assert(ranges_load(argv[1],m.total,&copy)==1);assert(ranges_end(&copy,0)==m.total);
 puts("range holes, latest demand, reuse, bounds, atomic publication: PASS");return 0;
}
