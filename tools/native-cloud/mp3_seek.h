/* SPDX-License-Identifier: MIT. minimp3 header helpers must be included first. */
/* A seek index predicts a byte position, not a frame boundary. Validate
 * consecutive headers once after each reset, then trust only the exact
 * frame length consumed by the system codec. */
static inline int stock_mp3_frame(const unsigned char *data,int length,int synced,int *skip){
 int frame=0,free_bytes=0;
 *skip=0;
 if(length<4)return 0;
 if(synced){
  if(!hdr_valid(data)||!hdr_bitrate_kbps(data))return 0;
  frame=hdr_frame_bytes(data,0)+hdr_padding(data);
 }else *skip=mp3d_find_frame(data,length,&free_bytes,&frame);
 if(frame<=4||free_bytes||*skip<0||*skip>length-frame)return 0;
 const unsigned char *header=data+*skip;
 if(HDR_GET_LAYER(header)!=1)return 0;
 return frame;
}
struct mp3_seek_index {uint64_t start,bytes,frames;unsigned rate,kbps,frame_samples;int toc_valid;unsigned char toc[100];};
static uint32_t mp3_be32(const unsigned char*p){return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static int mp3_seek_index(struct mp3_seek_index*i,const unsigned char*data,size_t size,uint64_t start,uint64_t total){
 memset(i,0,sizeof(*i));if(size<4||start>=total)return 0;
 size_t first=0;while(first+4<=size&&(!hdr_valid(data+first)||HDR_GET_LAYER((data+first))!=1))first++;
 if(first+4>size)return 0;const unsigned char*h=data+first;
 i->start=start+first;if(i->start>=total)return 0;i->bytes=total-i->start;
 i->rate=hdr_sample_rate_hz(h);i->kbps=hdr_bitrate_kbps(h);i->frame_samples=hdr_frame_samples(h);
 if(!i->kbps)return 0; /* Free-format needs an index, not a guessed bitrate. */
 size_t x=first+4+(HDR_IS_MONO(h)?(HDR_TEST_MPEG1(h)?17:9):(HDR_TEST_MPEG1(h)?32:17));
 if(x+8<=size&&(!memcmp(data+x,"Xing",4)||!memcmp(data+x,"Info",4))){
  unsigned flags=mp3_be32(data+x+4);x+=8;
  if((flags&7)!=7||x+108>size)return 0;
  i->frames=mp3_be32(data+x);uint64_t bytes=mp3_be32(data+x+4);x+=8;
  if(!i->frames||!bytes||bytes>i->bytes)return 0;i->bytes=bytes;
  memcpy(i->toc,data+x,100);for(unsigned k=1;k<100;k++)if(i->toc[k]<i->toc[k-1])return 0;
  i->toc_valid=1;return 1;
 }
 /* No advertised VBR index: recognize a constant-rate prefix. If a later
  * frame changes bitrate the player invalidates this fast-path. */
 unsigned count=0;for(size_t at=first;at+4<=size&&count<32;count++){
  const unsigned char*p=data+at;if(!hdr_compare(h,p)||hdr_bitrate_kbps(p)!=i->kbps)return 0;
  int length=hdr_frame_bytes(p,0)+hdr_padding(p);if(length<=4)return 0;at+=(size_t)length;
 }
 return count>=8;
}
static int mp3_seek_plan(const struct mp3_seek_index*i,uint64_t ms,uint64_t*offset,uint64_t*samples){
 if(!i->rate||!i->kbps||!i->bytes)return 0;uint64_t before=ms>500?ms-500:0,relative;
 if(i->toc_valid){
  double duration=(double)i->frames*i->frame_samples*1000/i->rate;
  double percent=(double)before*100/duration;if(percent>99.999)percent=99.999;
  unsigned k=(unsigned)percent;double a=i->toc[k],b=k==99?256:i->toc[k+1];
  relative=(uint64_t)((a+(b-a)*(percent-k))*i->bytes/256);*samples=before*i->rate/1000;
 }else {relative=before*i->kbps/8;*samples=relative*8*i->rate/(i->kbps*1000);}
 if(relative>=i->bytes)relative=i->bytes>16384?i->bytes-16384:0;
 *offset=i->start+relative;return 1;
}
