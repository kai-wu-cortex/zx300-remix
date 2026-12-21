/* SPDX-License-Identifier: MIT. Fixed-size, last-attempt diagnostic snapshot.
 * No URI, song ID, PID, worker line, token, or authorization input. */
#ifndef ZX_SONY_ONLINE_DIAGNOSTICS_H
#define ZX_SONY_ONLINE_DIAGNOSTICS_H
#include "sony_diagnostics.h"
struct so_diagnostic {
 struct sd_diagnostic reader,indexer;
 uint64_t began,observed_at;
 uint32_t reason,result;
 bool terminal,stopping,quarantined,stop_pending;
};
static bool sd_json(cJSON *owner,const char *name,const struct sd_diagnostic *d){
 cJSON *v=cJSON_AddObjectToObject(owner,name);if(!v)return false;
#define N(k,x) do{if(!cJSON_AddNumberToObject(v,k,(double)(x)))return false;}while(0)
 N("firstReason",d->first_reason);N("lastReason",d->last_reason);
 N("firstPhase",d->first_phase);N("lastPhase",d->last_phase);N("errno",d->last_errno);
 N("incidents",d->incidents);N("frames",d->frames);N("invalidFrames",d->invalid_frames);
 N("eofCount",d->eofs);N("drainRequests",d->drain_requests);N("drainWrites",d->drain_writes);N("exitKind",d->exit_kind);
 if(d->exit_kind==SD_EXIT_NORMAL||d->exit_kind==SD_EXIT_SIGNALED)N("exitCode",d->exit_code);
 if(!cJSON_AddBoolToObject(v,"finishKnown",d->finish_known))return false;
 if(d->finish_known&&!cJSON_AddBoolToObject(v,"finishClean",d->finish_clean))return false;
#undef N
 return true;
}
static bool so_json(const struct so_diagnostic *d,uint64_t now,cJSON *owner){
 if(!d->began)return true;
 cJSON *v=cJSON_AddObjectToObject(owner,"sonyOnlineDiagnostics");if(!v)return false;
 if(!cJSON_AddNumberToObject(v,"schema",1)||!cJSON_AddNumberToObject(v,"reason",d->reason)||
    !cJSON_AddBoolToObject(v,"terminal",d->terminal)||!cJSON_AddBoolToObject(v,"stopping",d->stopping)||
    !cJSON_AddBoolToObject(v,"quarantined",d->quarantined)||
    !cJSON_AddBoolToObject(v,"stopPending",d->stop_pending)||
    !cJSON_AddBoolToObject(v,"timeOrdered",now>=d->observed_at))return false;
 if(now>=d->observed_at&&!cJSON_AddNumberToObject(v,"observationAgeMs",(double)(now-d->observed_at)))return false;
 if(d->terminal&&d->result&&!cJSON_AddNumberToObject(v,"terminalResult",d->result))return false;
 return sd_json(v,"reader",&d->reader)&&sd_json(v,"indexer",&d->indexer);
}
#endif
