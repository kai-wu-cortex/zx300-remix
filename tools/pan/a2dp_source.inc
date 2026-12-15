/* SPDX-License-Identifier: MIT
 * Experimental PAN + A2DP source in one BTstack run loop. Uses the pinned
 * upstream A2DP API and Bluedroid SBC encoder; upstream license still applies
 * to those linked components (see dependencies.json / LICENSES directory).
 * No test tone, auto-discovery pairing, Sony keys, or host Bluetooth daemon.
 */
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include "classic/a2dp_source.h"
#include "classic/avdtp_source.h"
#include "classic/btstack_sbc_bluedroid.h"
#include "audio_ring.h"
#define AUDIO_SOCK "/tmp/zx300-pan-r22/audio.sock"
#define AUDIO_STATE "/tmp/zx300-pan-r22/audio-status"
static struct {
 bd_addr_t peer;bool enabled,configured,opened,streaming,pending,starting,eof,bonding;
 uint16_t cid;uint8_t seid;unsigned reconnect_attempt;bool reconnect_blocked;
 uint8_t capabilities[4],configuration[4],record[256];
 const btstack_sbc_encoder_t *encoder;btstack_sbc_encoder_bluedroid_t encoder_state;
 btstack_timer_source_t tick;btstack_data_source_t listener,input;
 int listen_fd,fd;pid_t producer_pid;uint8_t header[12];size_t header_used;
 struct audio_ring ring;
 uint8_t packet[1024];uint16_t packet_size,packet_frames;
 uint32_t timestamp,last_tick,budget,last_report,packets,underruns,send_errors,connect_after;
 uint32_t last_send,max_gap,pending_at,max_wait,late_ticks,started_at,start_timestamp;
 const char *state;
} audio={.listen_fd=-1,.fd=-1};
static void audio_begin(void);
static void audio_status(const char*state){
 audio.state=state;char tmp[]=AUDIO_STATE ".next";FILE*f=fopen(tmp,"w");if(!f)return;
 fprintf(f,"%s %u %u %u frames=%u ring=%zu max_gap=%u max_wait=%u late_ticks=%u stream_ms=%u\n",
  state,audio.packets,audio.underruns,audio.send_errors,audio.timestamp-audio.start_timestamp,audio.ring.used,
  audio.max_gap,audio.max_wait,audio.late_ticks,audio.started_at?btstack_run_loop_get_time_ms()-audio.started_at:0);
 fclose(f);rename(tmp,AUDIO_STATE);
}
static void audio_retry(void){
 if(!audio.enabled||audio.reconnect_blocked||audio.connect_after)return;
 unsigned delay=1000u<<(audio.reconnect_attempt<5?audio.reconnect_attempt:5);if(delay>30000)delay=30000;
 audio.reconnect_attempt++;audio.connect_after=btstack_run_loop_get_time_ms()+delay;
 printf("audio_reconnect attempt=%u delay_ms=%u\n",audio.reconnect_attempt,delay);audio_status("reconnecting");
}
static bool audio_peer_matches(const bd_addr_t addr){return audio.enabled&&!memcmp(addr,audio.peer,6);}
static void audio_input_close(void){
 if(audio.fd>=0){btstack_run_loop_remove_data_source(&audio.input);close(audio.fd);audio.fd=-1;}
 audio.header_used=audio.ring.head=audio.ring.used=0;audio.budget=0;
 audio.eof=false;
 /* A previously granted CAN_SEND event may still arrive. Discard its payload. */
 audio.packet_size=audio.packet_frames=0;
 if(audio.streaming&&audio.opened)a2dp_source_pause_stream(audio.cid,audio.seid);
}
static void audio_input_ready(btstack_data_source_t*ds,btstack_data_source_callback_type_t type){
 (void)ds;(void)type;
 if(audio.header_used<sizeof(audio.header)){
  ssize_t n=recv(audio.fd,audio.header+audio.header_used,sizeof(audio.header)-audio.header_used,MSG_DONTWAIT);
  if(n<0&&(errno==EAGAIN||errno==EINTR))return;
  if(n<=0){audio_input_close();return;}audio.header_used+=(size_t)n;
  if(audio.header_used!=sizeof(audio.header))return;
  static const uint8_t expected[12]={'Z','P','C','M',0x80,0xbb,0,0,2,0,0,0};
  if(memcmp(audio.header,expected,sizeof(expected))||!audio.configured||!audio.opened){audio_input_close();return;}
  static const uint8_t ready[8]={'Z','A','C','K',0x80,0xbb,0,0};
  if(send(audio.fd,ready,sizeof(ready),MSG_DONTWAIT|MSG_NOSIGNAL)!=(ssize_t)sizeof(ready)){audio_input_close();return;}
 }
 unsigned char block[4096];size_t room=AUDIO_RING_BYTES-audio.ring.used;
 if(!room){btstack_run_loop_disable_data_source_callbacks(&audio.input,DATA_SOURCE_CALLBACK_READ);return;}
 if(room>sizeof(block))room=sizeof(block);
 ssize_t n=recv(audio.fd,block,room,MSG_DONTWAIT);
 if(n>0)audio_ring_write(&audio.ring,block,(size_t)n);
 else if(!n){audio.eof=true;btstack_run_loop_disable_data_source_callbacks(&audio.input,DATA_SOURCE_CALLBACK_READ);}
 else if(errno!=EAGAIN&&errno!=EINTR)audio_input_close();
}
static void audio_accept(btstack_data_source_t*ds,btstack_data_source_callback_type_t type){
 (void)ds;(void)type;int fd=accept4(audio.listen_fd,NULL,NULL,SOCK_NONBLOCK|SOCK_CLOEXEC);if(fd<0)return;
 struct ucred cred;socklen_t size=sizeof(cred);
 if(getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&cred,&size)||cred.uid!=0||!audio.opened||!audio.configured){close(fd);return;}
 /* Track changes reap the old decoder before starting a new one. Let the new
  * producer supersede its tail; a live decoder cannot be silently displaced. */
 if(audio.fd>=0&&(audio.eof||(audio.producer_pid>1&&kill(audio.producer_pid,0)<0&&errno==ESRCH)))audio_input_close();
 if(audio.fd>=0){close(fd);return;}
 audio.fd=fd;audio.producer_pid=cred.pid;audio.header_used=0;audio.ring.head=audio.ring.used=0;audio.eof=false;
 btstack_run_loop_set_data_source_fd(&audio.input,fd);btstack_run_loop_set_data_source_handler(&audio.input,audio_input_ready);
 btstack_run_loop_enable_data_source_callbacks(&audio.input,DATA_SOURCE_CALLBACK_READ);btstack_run_loop_add_data_source(&audio.input);
}
static void audio_timer(btstack_timer_source_t*t){
 btstack_run_loop_set_timer(t,5);btstack_run_loop_add_timer(t);
 uint32_t now=btstack_run_loop_get_time_ms(),dt=now-audio.last_tick;audio.last_tick=now;
 if(audio.connect_after&&(int32_t)(now-audio.connect_after)>=0){audio.connect_after=0;audio_begin();}
 if(now-audio.last_report>=1000){audio.last_report=now;audio_status(audio.state?audio.state:"idle");}
 /* Keep 200 ms of PCM ahead of the radio; opening the socket is not yet a
  * promise that the decoder has produced a playable buffer. */
 if(audio.fd>=0&&audio.header_used==12&&!audio.streaming&&!audio.starting&&
    (audio.ring.used>=38400||(audio.eof&&audio.ring.used))){
  audio.starting=true;
  if(a2dp_source_start_stream(audio.cid,audio.seid)){audio.starting=false;audio_status("start-failed");audio_input_close();}
 }
 if(audio.fd<0||!audio.streaming||!audio.encoder){audio.budget=0;return;}
 if(dt>20)audio.late_ticks++;
 /* Preserve up to 320 ms of scheduling debt. A 20 ms cap discarded elapsed
  * time whenever ACL credits arrived late, starving the headset clock. */
 audio.budget+=dt>320?15360:dt*48;if(audio.budget>15360)audio.budget=15360;
 if(audio.pending)return;
 if(audio.eof&&!audio.ring.used){audio_input_close();return;}
 unsigned frames=audio.encoder->num_audio_frames(&audio.encoder_state);
 unsigned bytes=audio.encoder->sbc_buffer_length(&audio.encoder_state);
 int mtu=a2dp_max_media_payload_size(audio.cid,audio.seid);
 if(mtu>(int)sizeof(audio.packet))mtu=sizeof(audio.packet);
 unsigned batch=audio_sbc_batch(mtu,hci_max_acl_data_packet_length(),bytes);
 if(!frames||frames>256||!batch){audio_status("codec-error");audio_input_close();return;}
 if(audio.budget<batch*frames&&!audio.eof)return;
 audio.packet_size=1;audio.packet_frames=0;
 while(audio.packet_frames<batch&&audio.budget>=frames&&audio.packet_size+bytes<=(unsigned)mtu){
  int16_t pcm[512];
  if(audio.eof&&audio.ring.used<frames*4){
   size_t left=audio.ring.used;if(!left)break;
   if(left%4){audio_status("pcm-framing-error");audio_input_close();return;}
   memset(pcm,0,sizeof(pcm));audio_ring_read(&audio.ring,pcm,left);
  }else if(!audio_ring_read(&audio.ring,pcm,frames*4)){audio.underruns++;audio.budget=0;break;}
  audio.encoder->encode_signed_16(&audio.encoder_state,pcm,audio.packet+audio.packet_size);
  audio.packet_size+=bytes;audio.packet_frames++;audio.budget-=frames;
 }
 if(!audio.eof&&AUDIO_RING_BYTES-audio.ring.used>=4096)btstack_run_loop_enable_data_source_callbacks(&audio.input,DATA_SOURCE_CALLBACK_READ);
 if(audio.packet_frames){audio.packet[0]=audio.packet_frames;audio.pending=true;audio.pending_at=now;a2dp_source_stream_endpoint_request_can_send_now(audio.cid,audio.seid);}
}
static void audio_event(uint8_t type,uint16_t channel,uint8_t*p,uint16_t size){
 (void)channel;if(type!=HCI_EVENT_PACKET||size<3||hci_event_packet_get_type(p)!=HCI_EVENT_A2DP_META)return;
 switch(hci_event_a2dp_meta_get_subevent_code(p)){
 case A2DP_SUBEVENT_SIGNALING_CONNECTION_ESTABLISHED:{
  bd_addr_t addr;a2dp_subevent_signaling_connection_established_get_bd_addr(p,addr);
  unsigned status=a2dp_subevent_signaling_connection_established_get_status(p);printf("audio_signaling_status=%u\n",status);
  if(status){audio.cid=0;audio.reconnect_blocked=status==5||status==6||status==14;audio_status(audio.reconnect_blocked?"pairing-failed":"connect-failed");audio_retry();break;}
  uint16_t cid=a2dp_subevent_signaling_connection_established_get_a2dp_cid(p);
  if(!audio_peer_matches(addr)){a2dp_source_disconnect(cid);break;}audio.cid=cid;audio_status("configuring");break;
 }
 case A2DP_SUBEVENT_SIGNALING_MEDIA_CODEC_SBC_CONFIGURATION:{
  if(a2dp_subevent_signaling_media_codec_sbc_configuration_get_a2dp_cid(p)!=audio.cid)break;
  unsigned rate=a2dp_subevent_signaling_media_codec_sbc_configuration_get_sampling_frequency(p);
  unsigned channels=a2dp_subevent_signaling_media_codec_sbc_configuration_get_num_channels(p);
  unsigned mode=a2dp_subevent_signaling_media_codec_sbc_configuration_get_channel_mode(p);
  unsigned blocks=a2dp_subevent_signaling_media_codec_sbc_configuration_get_block_length(p);
  unsigned bands=a2dp_subevent_signaling_media_codec_sbc_configuration_get_subbands(p);
  unsigned pool=a2dp_subevent_signaling_media_codec_sbc_configuration_get_max_bitpool_value(p);
  unsigned allocation=a2dp_subevent_signaling_media_codec_sbc_configuration_get_allocation_method(p);
  if(rate!=48000||channels!=2||mode!=AVDTP_CHANNEL_MODE_STEREO||blocks!=16||bands!=8||pool>38||pool<2||allocation!=AVDTP_SBC_ALLOCATION_METHOD_LOUDNESS){audio.reconnect_blocked=true;audio_status("unsupported-codec");a2dp_source_disconnect(audio.cid);break;}
  audio.encoder=btstack_sbc_encoder_bluedroid_init_instance(&audio.encoder_state);
  audio.encoder->configure(&audio.encoder_state,SBC_MODE_STANDARD,blocks,bands,SBC_ALLOCATION_METHOD_LOUDNESS,rate,pool,SBC_CHANNEL_MODE_STEREO);
  /* Pinned Bluedroid exposes packet length only after its first encode. Prime
   * the filter with silence locally; do not transmit this diagnostic frame. */
  int16_t zero[256]={0};uint8_t scratch[1024];
  audio.encoder->encode_signed_16(&audio.encoder_state,zero,scratch);
  audio.configured=true;printf("audio_codec=SBC rate=%u channels=%u mode=%u bitpool=%u\n",rate,channels,mode,pool);break;
 }
 case A2DP_SUBEVENT_STREAM_ESTABLISHED:
  if(a2dp_subevent_stream_established_get_a2dp_cid(p)!=audio.cid)break;
  if(a2dp_subevent_stream_established_get_status(p)){audio_status("stream-failed");if(a2dp_source_disconnect(audio.cid)){audio.cid=0;audio_retry();}break;}
  audio.opened=true;audio.connect_after=0;audio.reconnect_attempt=0;audio_status("ready");puts("audio_ready=1");break;
 case A2DP_SUBEVENT_STREAM_STARTED:
  if(a2dp_subevent_stream_started_get_a2dp_cid(p)!=audio.cid)break;
  audio.streaming=true;audio.starting=false;audio.last_tick=btstack_run_loop_get_time_ms();audio.budget=9600;
  /* Send the 200 ms prebuffer ahead of playback, then pace normally. Keeping
   * it only in the host FIFO cannot protect earbuds from a radio stall. */
  audio.started_at=audio.last_send=audio.last_tick;audio.max_gap=audio.max_wait=audio.late_ticks=0;audio.start_timestamp=audio.timestamp;audio_status("streaming");
  if(audio.fd<0)a2dp_source_pause_stream(audio.cid,audio.seid);
  break;
 case A2DP_SUBEVENT_STREAMING_CAN_SEND_MEDIA_PACKET_NOW:
  if(a2dp_subevent_streaming_can_send_media_packet_now_get_a2dp_cid(p)!=audio.cid)break;
  audio.pending=false;
  if(audio.streaming&&audio.packet_frames){
   uint32_t now=btstack_run_loop_get_time_ms();unsigned wait=now-audio.pending_at;if(wait>audio.max_wait)audio.max_wait=wait;
   uint8_t r=a2dp_source_stream_send_media_payload_rtp(audio.cid,audio.seid,0,audio.timestamp,audio.packet,audio.packet_size);
   if(r){audio.send_errors++;audio_status("send-error");audio_input_close();}
   else {unsigned gap=now-audio.last_send;if(gap>audio.max_gap)audio.max_gap=gap;audio.last_send=now;audio.timestamp+=audio.packet_frames*audio.encoder->num_audio_frames(&audio.encoder_state);audio.packets++;}
  }audio.packet_size=audio.packet_frames=0;break;
 case A2DP_SUBEVENT_STREAM_SUSPENDED:
  if(a2dp_subevent_stream_suspended_get_a2dp_cid(p)!=audio.cid)break;
  audio.streaming=false;audio.starting=false;audio.pending=false;audio_status("ready");
  /* A new song can attach while suspend is in flight; timer prebuffers it. */
  break;
 case A2DP_SUBEVENT_STREAM_RELEASED:
  if(a2dp_subevent_stream_released_get_a2dp_cid(p)!=audio.cid)break;
  audio.opened=audio.streaming=audio.configured=audio.starting=audio.pending=false;audio_input_close();
  /* Release signaling too; establishing a second stream on a stale CID fails. */
  if(audio.cid&&a2dp_source_disconnect(audio.cid)==0)break;
  audio.cid=0;audio_retry();break;
 case A2DP_SUBEVENT_SIGNALING_CONNECTION_RELEASED:
  if(a2dp_subevent_signaling_connection_released_get_a2dp_cid(p)!=audio.cid)break;
  audio.opened=audio.streaming=audio.configured=audio.starting=audio.pending=false;audio.cid=0;audio_input_close();audio_status("disconnected");audio_retry();break;
 default:break;
 }
}
static void audio_begin(void){
 if(!audio.enabled||audio.cid||audio.bonding||audio.reconnect_blocked)return;
 link_key_t key;link_key_type_t kind;
 bool bonded=gap_get_link_key_for_bd_addr(audio.peer,key,&kind);
 volatile uint8_t *wipe=key;for(unsigned i=0;i<sizeof(key);i++)wipe[i]=0;
 if(!bonded){
  audio.bonding=true;audio_status("pairing");puts("audio_pairing_required=1");
  unsigned status=gap_dedicated_bonding(audio.peer,0);
  if(status){audio.bonding=false;audio_status("pairing-failed");printf("audio_bond_start_error=%u\n",status);}
  return;
 }
 audio_status("connecting");unsigned status=a2dp_source_establish_stream(audio.peer,&audio.cid);printf("audio_connect_start=%u\n",status);
 if(status){audio.cid=0;audio_status("connect-failed");audio_retry();}
}
static void audio_bonded(unsigned status){
 audio.bonding=false;printf("audio_bond_status=%u\n",status);
 if(status){audio.reconnect_blocked=true;audio_status("pairing-failed");}
 /* Dedicated bonding completes inside the old ACL's disconnection callback.
  * Let that connection be freed before asking L2CAP for a new SDP channel. */
 else audio.connect_after=btstack_run_loop_get_time_ms()+250;
}
static void audio_cleanup(void){audio_input_close();if(audio.listen_fd>=0){close(audio.listen_fd);unlink(AUDIO_SOCK);}unlink(AUDIO_STATE);}
static int audio_init(void){
 const char*peer=getenv("ZX300_A2DP_PEER");if(!peer||!*peer)return 0;
 if(strlen(peer)!=17||!sscanf_bd_addr(peer,audio.peer)||!memcmp(audio.peer,target,6))return -1;
 audio.enabled=true;
 /* Fixed first implementation: stereo SBC at 48 kHz, bitpool <=38 (~264 kbit/s).
  * Narrow capabilities avoid ambiguous encoder formats and bound radio load. */
 audio.capabilities[0]=(AVDTP_SBC_48000<<4)|AVDTP_SBC_STEREO;
 audio.capabilities[1]=(AVDTP_SBC_BLOCK_LENGTH_16<<4)|(AVDTP_SBC_SUBBANDS_8<<2)|AVDTP_SBC_ALLOCATION_METHOD_LOUDNESS;
 audio.capabilities[2]=2;audio.capabilities[3]=38;
 a2dp_source_init();a2dp_source_register_packet_handler(audio_event);
 avdtp_stream_endpoint_t*endpoint=a2dp_source_create_stream_endpoint(AVDTP_AUDIO,AVDTP_CODEC_SBC,audio.capabilities,4,audio.configuration,4);
 if(!endpoint)return -1;
 audio.seid=avdtp_stream_endpoint_seid(endpoint);avdtp_set_preferred_sampling_frequency(endpoint,48000);
 a2dp_source_create_sdp_record(audio.record,sdp_create_service_record_handle(),AVDTP_SOURCE_FEATURE_MASK_PLAYER,"ZX300 audio",NULL);
 if(sdp_register_service(audio.record))return -1;
 struct sockaddr_un addr;memset(&addr,0,sizeof(addr));addr.sun_family=AF_UNIX;strcpy(addr.sun_path,AUDIO_SOCK);
 audio.listen_fd=socket(AF_UNIX,SOCK_STREAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);if(audio.listen_fd<0)return -1;
 unlink(AUDIO_SOCK);if(bind(audio.listen_fd,(void*)&addr,sizeof(addr))||chmod(AUDIO_SOCK,0600)||listen(audio.listen_fd,2))return -1;
 btstack_run_loop_set_data_source_fd(&audio.listener,audio.listen_fd);btstack_run_loop_set_data_source_handler(&audio.listener,audio_accept);
 btstack_run_loop_enable_data_source_callbacks(&audio.listener,DATA_SOURCE_CALLBACK_READ);btstack_run_loop_add_data_source(&audio.listener);
 btstack_run_loop_set_timer_handler(&audio.tick,audio_timer);btstack_run_loop_set_timer(&audio.tick,5);btstack_run_loop_add_timer(&audio.tick);
 audio_status("waiting-network");atexit(audio_cleanup);return 0;
}
