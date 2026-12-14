/* SPDX-License-Identifier: MIT. ZX300 MT8590 low-power playback PCM.
 * This is a hardware output, not a Sony PlayerService session. */
#ifndef ZX_PCM_LOWPOWER_H
#define ZX_PCM_LOWPOWER_H
#include <errno.h>
#include <string.h>
static int lp_device_matches(void){
    char line[128];
    FILE *f=fopen("/proc/asound/card0/pcm4p/info","r");
    if(!f)return 0;
    int match=0;
    while(fgets(line,sizeof(line),f))
        if(!strcmp(line,"id: cxd3778gf-icx-lowpower DAI_CXD3778GF_ICX-4\n"))match=1;
    fclose(f);
    return match;
}
/* PCM4 is stereo with >=8 periods of 3072..30720 bytes. Match measured
 * Sony hw_params for S16 44.1/48 kHz and S32 192 kHz. Other combinations
 * use the same duration targets, bounded by the driver's period limit. */
static int lp_configure(snd_pcm_t *handle,unsigned rate,snd_pcm_format_t format){
    unsigned frame_bytes=format==SND_PCM_FORMAT_S16_LE?4:format==SND_PCM_FORMAT_S32_LE?8:0;
    if(!frame_bytes||rate<8000||rate>192000)return -EINVAL;
    unsigned target=frame_bytes==4?rate:(rate+1)/2;
    snd_pcm_uframes_t period=(target+7)/8;
    if(period<3072/frame_bytes)period=3072/frame_bytes;
    if(period>30720/frame_bytes)period=30720/frame_bytes;
    unsigned periods=(target+period-1)/period;
    if(periods<8)periods=8;
    snd_pcm_uframes_t size=period*periods;
    snd_pcm_hw_params_t *hw;
    snd_pcm_sw_params_t *sw;
    snd_pcm_hw_params_alloca(&hw);
    snd_pcm_sw_params_alloca(&sw);
    int rc;
#define LP_CHECK(op) do {rc=(op);if(rc<0)return rc;} while(0)
    LP_CHECK(snd_pcm_hw_params_any(handle,hw));
    LP_CHECK(snd_pcm_hw_params_set_access(handle,hw,SND_PCM_ACCESS_RW_INTERLEAVED));
    LP_CHECK(snd_pcm_hw_params_set_format(handle,hw,format));
    LP_CHECK(snd_pcm_hw_params_set_channels(handle,hw,2));
    LP_CHECK(snd_pcm_hw_params_set_rate(handle,hw,rate,0));
    LP_CHECK(snd_pcm_hw_params_set_period_size(handle,hw,period,0));
    LP_CHECK(snd_pcm_hw_params_set_buffer_size(handle,hw,size));
    LP_CHECK(snd_pcm_hw_params(handle,hw));
    snd_pcm_uframes_t actual=0,step=0;
    LP_CHECK(snd_pcm_get_params(handle,&actual,&step));
    if(actual!=size||step!=period)return -EINVAL;
    LP_CHECK(snd_pcm_sw_params_current(handle,sw));
    LP_CHECK(snd_pcm_sw_params_set_start_threshold(handle,sw,size-period));
    LP_CHECK(snd_pcm_sw_params_set_avail_min(handle,sw,period));
    LP_CHECK(snd_pcm_sw_params(handle,sw));
#undef LP_CHECK
    return 0;
}
#endif
