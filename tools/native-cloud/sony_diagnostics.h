/* SPDX-License-Identifier: MIT. Observation only; never consulted by control. */
#ifndef ZX_SONY_DIAGNOSTICS_H
#define ZX_SONY_DIAGNOSTICS_H
#include <stdbool.h>
#include <stdint.h>
enum sd_reason {
 SD_NONE=0, SD_START_ARGUMENT=1, SD_SOURCE_OPEN=2, SD_SOURCE_HEADER=3,
 SD_SOURCE_IDENTITY=4, SD_HELPER_IDENTITY=5, SD_PIPE_SETUP=6,
 SD_WORKER_INIT=7, SD_FORK=8, SD_BIND_REJECTED=9, SD_TAKE_REJECTED=10,
 SD_CONTROL_WRITE=11, SD_DRAIN_STARTING=12, SD_DRAIN_REJECTED=13,
 SD_CLOCK_BACKWARD=14, SD_HEARTBEAT_TIMEOUT=15, SD_DRAIN_TIMEOUT=16,
 SD_EVENT_READ=17, SD_INVALID_FRAME=18, SD_TRUNCATED_EOF=19,
 SD_EXIT_NONZERO=20, SD_EXIT_SIGNAL=21, SD_WAITPID=22,
 SD_RELEASE_UNACKNOWLEDGED=23, SD_FORCED_KILL=24, SD_GRANT_EXPIRED=25, SD_DRAIN_DEFERRED=26,
 SD_INDEX_ARGUMENT=30, SD_INDEX_REQUEST=31, SD_INDEX_CHANNEL=32,
 SD_INDEX_SEND=33, SD_INDEX_FORK=34, SD_INDEX_RECV=35,
 SD_INDEX_EOF=36, SD_INDEX_REPORT=37, SD_INDEX_STALE=38,
 SD_INDEX_TRANSITION=39, SD_INDEX_CANDIDATE=40,
 SD_ONLINE_CANCEL=50, SD_ONLINE_SOURCE=51, SD_ONLINE_HEADER=52,
 SD_ONLINE_IDLE_EXPIRED=53, SD_ONLINE_START_FAILED=54
};
enum { SD_EXIT_UNKNOWN=0, SD_EXIT_NORMAL=1, SD_EXIT_SIGNALED=2, SD_EXIT_UNREAPED=3 };
struct sd_diagnostic {
 uint32_t first_reason,last_reason,first_phase,last_phase;
 uint32_t incidents,frames,invalid_frames,eofs,drain_requests,drain_writes;
 uint32_t exit_kind,finish_known,finish_clean;
 int exit_code,last_errno;
 uint64_t observed_at;
};
static inline void sd_inc(uint32_t *v){if(*v<UINT32_MAX)++*v;}
static inline void sd_note(struct sd_diagnostic *d,uint32_t reason,uint32_t phase,int error,uint64_t at){
 if(!d)return;
 if(!d->first_reason){d->first_reason=reason;d->first_phase=phase;}
 d->last_reason=reason;d->last_phase=phase;d->last_errno=error;d->observed_at=at;sd_inc(&d->incidents);
}
static inline void sd_exit(struct sd_diagnostic *d,uint32_t kind,int code,uint64_t at){
 d->exit_kind=kind;d->exit_code=code;d->observed_at=at;
}
#endif
