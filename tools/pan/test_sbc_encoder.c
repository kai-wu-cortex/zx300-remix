/* SPDX-License-Identifier: MIT
 * Encode-only diagnostic: no Bluetooth, PCM device, files or audible output.
 */
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include "classic/btstack_sbc_bluedroid.h"
int main(void){
 btstack_sbc_encoder_bluedroid_t state;
 const btstack_sbc_encoder_t *e=btstack_sbc_encoder_bluedroid_init_instance(&state);
 assert(!e->configure(&state,SBC_MODE_STANDARD,16,8,SBC_ALLOCATION_METHOD_LOUDNESS,48000,38,SBC_CHANNEL_MODE_STEREO));
 assert(e->num_audio_frames(&state)==128);
 int16_t input[256];uint8_t output[1024];for(int i=0;i<256;i++)input[i]=(int16_t)(i*97-12000);
 e->encode_signed_16(&state,input,output);assert(e->sbc_buffer_length(&state)==88);
 struct timespec before,after;clock_gettime(CLOCK_MONOTONIC,&before);
 for(unsigned n=0;n<3750;n++){e->encode_signed_16(&state,input,output);assert(output[0]==0x9c&&output[2]==38);}
 clock_gettime(CLOCK_MONOTONIC,&after);
 double elapsed=(after.tv_sec-before.tv_sec)+(after.tv_nsec-before.tv_nsec)/1e9;
 printf("SBC: 10 seconds encoded in %.3f seconds; 264000 bit/s; headers/size PASS\n",elapsed);
 return 0;
}
