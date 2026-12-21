/* SPDX-License-Identifier: MIT. Included after the local playback service.
 * Consume an exact ticket once, even if ownership has changed. Sony's live
 * folder delegate performs the final row check and starts playback. */
#ifndef ZX_SONY_RELEASE_H
#define ZX_SONY_RELEASE_H
/* Ordinary exit also exposes Sony's play button. Child teardown clears
 * pcm4_open before input grabs and low power cleanup necessarily finish. */
static struct { bool pending; uint64_t since; } sony_exit;
static void sony_exit_begin(void){
 sony_exit.pending=true;sony_exit.since=0;
}
static bool sony_exit_wait(uint64_t t){
 if(!sony_exit.pending)return false;
 if(native.active||native.player||native.pcm4_open||!ZX_SONY_KEYS_RELEASED||
    decoder_power_pending()||!audio_idle_checked(true)){
  sony_exit.since=0;return true;
 }
 if(!sony_exit.since||t<sony_exit.since||t-sony_exit.since>1000)sony_exit.since=t;
 if(t-sony_exit.since<150)return true;
 sony_exit.pending=false;return false;
}
/* Losing the original jack invalidates the handoff for the entire session.
 * Reconnecting on the same port must not revive a pending effect request. */
static unsigned sony_session_ticket(void){
 if(!sony_reader.released)return 0;
 if(sony_reader.jack<=0||sony_jack_kind(sony_reader.balanced)!=sony_reader.jack){
  sony_forget();return 0;
 }
 return sony_reader.ticket;
}
static bool sony_release_grant(const char *text,uint64_t t,bool busy){
 char expected[16];snprintf(expected,sizeof(expected),"%u",sony_reader.ticket);
 if(!sony_reader.direct||!sony_reader.ticket||strcmp(expected,text))return false;
 sony_reader.direct=false;
 bool ok=!busy&&!sony_exit.pending&&sony_reader.armed&&t>=sony_reader.armed&&t-sony_reader.armed<5000&&
         !native.active&&!native.player&&!native.pcm4_open&&!decoder_power_pending()&&
         !batch.running&&!native.clearing&&ZX_SONY_KEYS_RELEASED&&audio_idle_checked(true)&&
         !strcmp(native_output(),sony_reader.balanced?"balanced":"wired")&&
         sony_confirm_target(sony_target.id)&&sony_reader.jack>0&&
         sony_jack_kind(sony_reader.balanced)==sony_reader.jack;
 if(!ok)sony_forget();
 else sony_reader.released=true;
 return ok;
}
#endif
