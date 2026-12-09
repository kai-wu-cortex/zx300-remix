/* Fixture arguments: 24-bit/96k stereo FLAC and its signed 32-bit PCM. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define DR_FLAC_IMPLEMENTATION
#define DR_FLAC_NO_OGG
#include "vendor/dr_flac.h"
int main(int argc,char**argv){
 assert(argc==3);drflac*f=drflac_open_file(argv[1],NULL);assert(f&&f->sampleRate==96000&&f->bitsPerSample==24&&f->channels==2);
 FILE*pcm=fopen(argv[2],"rb");assert(pcm);int32_t got[512*2],expected[512*2];uint64_t total=0;
 for(;;){uint64_t n=drflac_read_pcm_frames_s32(f,512,got);if(!n)break;assert(fread(expected,sizeof(int32_t),n*2,pcm)==n*2);assert(!memcmp(got,expected,n*2*sizeof(int32_t)));total+=n;}
 assert(total==f->totalPCMFrameCount&&total==9600);assert(drflac_seek_to_pcm_frame(f,4800));assert(drflac_read_pcm_frames_s32(f,32,got)==32);assert(!fseek(pcm,4800*8,SEEK_SET));assert(fread(expected,8,32,pcm)==32);assert(!memcmp(got,expected,256));fclose(pcm);drflac_close(f);
 unsigned char invalid[100]={0};assert(!drflac_open_memory(invalid,sizeof(invalid),NULL));puts("FLAC exact 24-bit/96k decode, seek and invalid-file checks passed");return 0;
}
