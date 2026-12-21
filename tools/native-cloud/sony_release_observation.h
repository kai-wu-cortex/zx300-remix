/* SPDX-License-Identifier: MIT. A bounded observation, never a grant.
 * Consumers must additionally bind launcher hash/PID/start/boot themselves. */
#ifndef ZX_SONY_RELEASE_OBSERVATION_H
#define ZX_SONY_RELEASE_OBSERVATION_H
#include <stdbool.h>
#include <stdint.h>
enum { SR_FRESH_MS=250, SR_STABLE_MS=150, SR_SAMPLE_MS=50 };
enum {
 SR_KEYS_KNOWN=1u, SR_KEYS_RELEASED=2u, SR_INACTIVE=4u,
 SR_PLAYER_ABSENT=8u, SR_DECODER_DETACHED=16u, SR_PCM_CLOSED=32u,
 SR_POWER_CLEAR=64u, SR_AUDIO_IDLE=128u, SR_ALL=255u
};
struct sr_observation {
 uint64_t observed_at,stable_ms;
 uint32_t generation,sequence,facts;
 bool valid,released;
};
struct sr_history {
 uint64_t last,stable_since;
 uint32_t generation,sequence;
 bool stable;
};
static inline struct sr_observation sr_observe(struct sr_history *h,uint32_t generation,
                                              uint32_t facts,uint64_t begin,uint64_t end){
 struct sr_observation o={.observed_at=end,.generation=generation,.facts=facts};
 if(h->sequence<UINT32_MAX)h->sequence++;
 o.sequence=h->sequence;
 o.valid=generation&&generation!=UINT32_MAX&&h->sequence!=UINT32_MAX&&
         (facts&SR_KEYS_KNOWN)&&end>=begin&&end-begin<=SR_SAMPLE_MS&&
         (!h->last||begin>=h->last);
 if(!o.valid||facts!=SR_ALL){h->stable=false;h->stable_since=0;}
 else {
  if(!h->stable||generation!=h->generation||begin<h->last||begin-h->last>SR_FRESH_MS){
   h->stable=true;h->stable_since=end;
  }
  o.stable_ms=end-h->stable_since;
  o.released=o.stable_ms>=SR_STABLE_MS;
 }
 h->last=end;h->generation=generation;return o;
}
static inline bool sr_fresh(const struct sr_observation *o,uint64_t now,
                            uint32_t generation,uint32_t previous_sequence){
 return o&&o->valid&&o->released&&o->facts==SR_ALL&&generation&&
        o->generation==generation&&o->sequence>previous_sequence&&
        now>=o->observed_at&&now-o->observed_at<=SR_FRESH_MS;
}
#endif
