/* SPDX-License-Identifier: MIT. One decoder process per track. */
#ifndef ZX_REMIX_DSP_H
#define ZX_REMIX_DSP_H
#ifdef ZX300_RUST_LITE
extern void zx_dsp_reset(void *);
extern uint32_t zx_dsp_block(void *,void *,uint32_t,uint32_t,uint32_t,uint32_t);
static _Alignas(8) unsigned char remix_state[2048];
static unsigned remix_flags,remix_result,remix_sent;
static bool remix_started;
static void remix_discontinuity(void){
    if(remix_flags)zx_dsp_reset(remix_state);
    remix_result=0;
}
/* Only the priming command before decoding can opt in. */
static bool remix_command(const char *s){
    if(remix_flags||remix_started||strncmp(s,"dsp ",4)||s[4]<'1'||s[4]>'7'||s[5])return false;
    remix_flags=(unsigned)(s[4]-'0');
    remix_discontinuity();
    return true;
}
static void remix_block(void *data,unsigned frames,unsigned rate,unsigned bits,unsigned channels,bool wireless){
    remix_started=true;
    if(!remix_flags||wireless||channels!=2){remix_result=0;return;}
    remix_result=zx_dsp_block(remix_state,data,frames,rate,bits,remix_flags);
}
/* Only 128 kbit/s MP3 showed a useful gain in the codec test. Use the
 * actual frame header, never a requested quality or a stale estimate.
 * The mask is per decoder. Do not switch back on for later VBR frames. */
static void remix_mp3_block(void *data,unsigned frames,unsigned rate,unsigned channels,
                            bool wireless,int kbps){
    if(kbps!=128)remix_flags&=~2u;
    remix_block(data,frames,rate,16,channels,wireless);
}
static void remix_report(void){
    if(remix_result==remix_sent)return;
    printf("{\"dspActive\":%u,\"hxMode\":%u}\n",remix_result&255,remix_result>>8);
    remix_sent=remix_result;
}
#else
#define remix_discontinuity() ((void)0)
#define remix_command(s) false
#define remix_block(data,frames,rate,bits,channels,wireless) ((void)0)
#define remix_mp3_block(data,frames,rate,channels,wireless,kbps) ((void)0)
#define remix_report() ((void)0)
#endif
#endif
