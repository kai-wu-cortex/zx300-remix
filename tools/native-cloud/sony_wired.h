/* SPDX-License-Identifier: MIT
 * Own the complete-file transition in the existing service loop. Nothing on
 * this branch opens PCM or advances the queue. RX2 lookup and handoff are
 * independent checks in http.h, after the cache writer has completed. */
#ifndef ZX_SONY_WIRED_H
#define ZX_SONY_WIRED_H
extern uint32_t zx_sony_prepare(int32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
enum { SONY_WAIT=0, SONY_SAVE=1, SONY_VERIFY=2 };
static unsigned sony_writer_state(const char *path,const char *id){
    for(int i=0;i<2;i++){
        if(!*path || strcmp(cache_saves[i].path,path)||strcmp(cache_saves[i].id,id))continue;
        return cache_saves[i].pid?1:cache_saves[i].committed?2:3;
    }
    return cache_saves[0].pid?1:0;
}
static void sony_prepare_file(int progress){
    if(native.player||native.pcm4_open||native_wireless_audio()){
        native_decoder_failure("音频输出已变化，请确认后重新选歌");return;
    }
    const char *id=nstr(native_song(),"id");
    if(!native_id(id)){native_decoder_failure("歌曲信息已变化，请重新选歌");return;}
    const char *path=native.stream_path;
    unsigned published=native.offline?1:(!native.stream.pid&&native_announced()?2:0);
    unsigned plan=zx_sony_prepare(progress,native.received,native.total,native.stream.pid>0,
                                  published,sony_writer_state(path,id));
    if(plan==SONY_WAIT)return;
    if(plan==SONY_SAVE){
        native_save_audio(path,native_song(),0);
        if(sony_writer_state(path,id)==1)return;
    }
    if(plan!=SONY_VERIFY){
        native.stream_failed=true;
        native_decoder_failure("未能保存完整歌曲，请检查存储空间后重试");return;
    }
    /* Offer one fresh ticket for this selection. The app asks for the
     * actual file only on the player page, never from a background tick. */
    native.waiting=native.ended=false;
    native.start_seek=0;
    native.elapsed=0;
    native.message[0]=0;
    if(!++native.sony_sequence)native.sony_sequence++;
    native.sony_ready=native.sony_sequence;
}
#endif
