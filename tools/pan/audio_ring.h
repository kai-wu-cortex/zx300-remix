/* SPDX-License-Identifier: MIT. Bounded S16 stereo FIFO; one event-loop owner. */
#ifndef ZX300_AUDIO_RING_H
#define ZX300_AUDIO_RING_H
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define AUDIO_RING_BYTES 65536
/* The peer MTU here already excludes RTP. The controller's ACL payload
 * still has to fit L2CAP (4), RTP (12) and the SBC frame count (1).
 * Avoid a second ACL credit only if doing so improves frames per credit.
 * Leave room to catch up after a late 5 ms tick at 375 frames/second. */
static inline unsigned audio_sbc_batch(int mtu, unsigned acl, unsigned frame_bytes){
 if(mtu<=1||!frame_bytes)return 0;
 unsigned batch=((unsigned)mtu-1)/frame_bytes;
 if(batch>8)batch=8;
 unsigned single=acl>17?(acl-17)/frame_bytes:0;
 if(single>=4&&single<batch&&2*single>batch)return single;
 return batch;
}
struct audio_ring { unsigned char data[AUDIO_RING_BYTES];size_t head,used; };
static size_t audio_ring_write(struct audio_ring*r,const void*data,size_t n){
 if(n>AUDIO_RING_BYTES-r->used)return 0;
 size_t at=(r->head+r->used)%AUDIO_RING_BYTES,first=AUDIO_RING_BYTES-at;if(first>n)first=n;
 memcpy(r->data+at,data,first);memcpy(r->data,(const unsigned char*)data+first,n-first);r->used+=n;return n;
}
static size_t audio_ring_read(struct audio_ring*r,void*data,size_t n){
 if(n>r->used)return 0;
 size_t first=AUDIO_RING_BYTES-r->head;if(first>n)first=n;
 memcpy(data,r->data+r->head,first);memcpy((unsigned char*)data+first,r->data,n-first);
 r->head=(r->head+n)%AUDIO_RING_BYTES;r->used-=n;return n;
}
#endif
