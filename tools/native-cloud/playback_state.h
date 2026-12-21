/* SPDX-License-Identifier: MIT. Private service state, one owner per process. */
#include "playback_session.h"
#include "stream_start.h"
#if defined(ZX300_RUST_LITE) && defined(NETEASE_KEEP_SONGS) && defined(NETEASE_MUSIC_ROOT)
#define ZX_SONY_WIRED 1
#ifndef ZX_SONY_LIBRARY_ONLY
#define ZX_STOCK_DIRECT 1
#include "stock_route.h"
#endif
#endif
struct native_job {pid_t pid;char kind[24],arg[300],out[160],err[160];};
static struct playback_service_state {
 bool output_resume,transport_lost;uint64_t output_deadline,reconnect_deadline,reconnect_after;unsigned start_seek,reconnect_attempt,reconnect_position;
 bool download_recovering;uint64_t download_retry_at,download_deadline;unsigned download_attempt;
 bool buffering,tail_ready,active,paused,hold,waiting,ended,liked,stream_failed,offline,offline_only,clearing;bool key_down[KEY_MAX+1];uint64_t heartbeat;
 struct native_job jobs[5],stream,prefetch;
 unsigned prefetch_retries;uint64_t prefetch_retry_at;
 char thumb_id[24];unsigned thumb_revision;uint64_t thumb_started;
 char prefetch_path[512],prefetch_id[24],prefetch_cached_id[24];unsigned prefetch_received,prefetch_total;int prefetch_status;bool prefetch_failed;pid_t player;int player_in,player_out,volume,index;
 struct playback_session session;
 struct stream_start start;
 bool announced,decoder_error;
 uint64_t pipe_error_at;
 unsigned pause_generation;uint64_t pause_deadline;
 char stream_path[512],message[180];
 unsigned revision,art_revision,lyric_revision,volume_revision,art_attempts;uint64_t art_retry_at,art_last_attempt;bool art_ready;char kind[24],result[131072],lrc[65536];
 char qr_bits[12000];int qr_size;unsigned elapsed,received,total,source_rate,source_bits,source_channels,output_bits;
 unsigned pcm_buffer_ms,pcm_xruns,pcm_suspends,pcm_latency;
 unsigned lead_bytes;
 uint64_t lead_at;
 bool pcm4_open,pcm4_restore_idle,pcm4_stalled,jack_lost;
#ifdef ZX300_RUST_LITE
 unsigned dsp_requested,dsp_launched,dsp_active,hx_mode;
#ifdef ZX_SONY_WIRED
 bool sony_wired;
#ifdef ZX_STOCK_DIRECT
 bool stock_wired;
 enum stock_decoder stock;
 unsigned stock_rate;
 bool stock_balanced;
 char stock_song[19];
#endif
 uint32_t sony_sequence,sony_ready;
#endif
#endif
 cJSON *queue;
 unsigned queue_revision; /* advances on structural changes, not playhead changes */
} native={.player_in=-1,.player_out=-1,.volume=31};

static inline bool native_pcm_live(void){
 return native.active&&native.player>0&&!native.paused&&!native.ended;
}
#ifdef ZX_STOCK_DIRECT
/* Bind the first-frame report to the launched child, not to a queue index.
 * Sliding the cached catalog may move the same song to another row. */
static inline void native_stock_begin(const char *route,const char *id){
 if(!++native.sony_sequence)native.sony_sequence++;
 native.stock=native.stock_wired?STOCK_PENDING:STOCK_NONE;
 native.stock_rate=0;
 native.stock_balanced=!strcmp(route,"stock-balanced");
 native.stock_song[0]=0;
 size_t n=strlen(id);
 if(native.stock_wired&&n&&n<sizeof(native.stock_song))
  memcpy(native.stock_song,id,n+1);
}
static inline const char *native_stock_label(const char *output,const char *id){
 if(!native_pcm_live()||!native.stock_wired||native.sony_wired||
    !native.stock_song[0]||strcmp(native.stock_song,id)||
    strcmp(output,native.stock_balanced?"balanced":"wired")||
    native.waiting||native.buffering||native.download_recovering||native.output_resume||
    native.decoder_error||native.stream_failed||native.transport_lost||native.jack_lost||
    native.pcm4_stalled||native.session.buffer_timeout||native.pipe_error_at||
    (native.session.pending&((1u<<PB_PAUSE)|(1u<<PB_SEEK))))return "";
 return stock_label(native.stock);
}
/* Only the first codec event on this child's pipe can supply its rate.
 * Never fill in a missing rate from another event or keep conflicting data. */
static inline void native_stock_frame(bool mp3,bool flac,bool unavailable,double hz){
 if(!mp3&&!flac&&!unavailable)return;
 enum stock_decoder old=native.stock;
 native.stock=stock_event(old,mp3,flac,unavailable);
 unsigned rate=stock_frame_rate(native.stock,hz);
 if(old==STOCK_PENDING)native.stock_rate=rate;
 else if(rate!=native.stock_rate)native.stock_rate=0;
}
/* Only allow a handoff from a known playing child. A replay of the same
 * song must not accept an old menu or a previous child's confirmation. */
static inline uint32_t native_stock_ticket(const char *output,const char *id){
 if(!native.pcm4_open||(native.stock!=STOCK_MP3&&native.stock!=STOCK_FLAC))return 0;
 return *native_stock_label(output,id)?native.sony_sequence:0;
}
#endif
