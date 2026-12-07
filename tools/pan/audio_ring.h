/* SPDX-License-Identifier: MIT. Bounded S16 stereo FIFO; one event-loop owner. */
#ifndef ZX300_AUDIO_RING_H
#define ZX300_AUDIO_RING_H
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define AUDIO_RING_BYTES 65536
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
