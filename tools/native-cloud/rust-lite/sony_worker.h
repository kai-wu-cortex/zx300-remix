/* SPDX-License-Identifier: MIT
 * One parent-owned object per private sony-stream-reader pipe pair.
 * No I/O or allocation. Times are monotonic milliseconds on the same host.
 * Zero-initialize the worker, never inspect/copy/mutate its storage while
 * active, and serialize all calls. All arguments must be non-overlapping.
 */
#ifndef ZX_SONY_WORKER_H
#define ZX_SONY_WORKER_H
#include <stddef.h>
#include <stdint.h>

enum {
    ZX_SONY_INVALID=0, ZX_SONY_READY=1, ZX_SONY_SAMPLE=2, ZX_SONY_EVIDENCE=3,
    ZX_SONY_DRAINING=4, ZX_SONY_AWAIT_EXIT=5,
    ZX_SONY_CANDIDATE=6, ZX_SONY_ARMED=7, ZX_SONY_FILE_EVIDENCE=8,
    /* 10..12 are reserved by sp_step. No decoder or control authority. */
    ZX_SONY_SHARED_PCM=13, ZX_SONY_SHARED_FILE_PCM=14
};
enum { ZX_SONY_STEREO35=35, ZX_SONY_BALANCED44=44 };
enum { ZX_SONY_MP3=1, ZX_SONY_FLAC=2 };
enum { ZX_SONY_UNKNOWN=0, ZX_SONY_PLAYER=1, ZX_SONY_SHARED=2, ZX_SONY_SCANNER=3,
       ZX_SONY_SHARED_TASK=4 };
enum { ZX_SONY_LINE_CAP=2560 }; /* reject lengths >= cap, never truncate */

struct zx_sony_worker { uint64_t opaque[48]; };
/* PlayerService queue fields. This is NOT a C++ TrackSequence. */
struct zx_sony_node { char uri[48]; uint32_t format; };
uint32_t zx_sony_tail_step(uint32_t,uint32_t,uint32_t,uint32_t,uint64_t);
uint32_t zx_sony_tail_after_repeat(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint64_t);
uint32_t zx_sony_transfer_phase(uint64_t,uint64_t,uint64_t,uint32_t,uint32_t);
/* Issue only after unique selection, pin and release checks. file is a
 * non-reused identity. audio_start is parsed, UINT32_MAX if unknown. */
struct zx_sony_approval {
    uint64_t ticket,issued_ms,generation,file;
    uint32_t entry,track,tracks,duration_ms,output,codec,total,audio_start;
};
/* Independent live observation. Only a verified PlayerService request
 * thread may use ZX_SONY_PLAYER. A shared process alone is insufficient.
 * playing is 0 or 1, or 2 for a single repeated whole-second tick.
 * A repeat never establishes playback. Pass NULL for unavailable data. */
struct zx_sony_transport {
    uint64_t ticket,generation,file,incarnation;
    uint32_t entry,track,tracks,duration_ms,output,playing,position_ms,reader,pid,tid;
};
struct zx_sony_event {
    uint64_t generation,ticket,handle,at_ms;
    uint32_t entry,position_ms,rate,bits,handles,pending;
    char path[48];
};

#ifdef __cplusplus
extern "C" {
#endif
uint32_t zx_sony_worker_init(struct zx_sony_worker *,const struct zx_sony_approval *,uint64_t now_ms);
uint32_t zx_sony_worker_stage(struct zx_sony_worker *,const struct zx_sony_approval *,uint64_t now_ms);
uint32_t zx_sony_worker_catalog(struct zx_sony_worker *,const struct zx_sony_approval *,uint64_t now_ms);
uint32_t zx_sony_worker_node(struct zx_sony_worker *,uint64_t now_ms,struct zx_sony_node *);
uint32_t zx_sony_worker_bind(struct zx_sony_worker *,uint64_t now_ms,const struct zx_sony_approval *,
                             const struct zx_sony_node *observed);
uint32_t zx_sony_worker_take(struct zx_sony_worker *,uint64_t now_ms,const struct zx_sony_approval *,
                             const struct zx_sony_node *observed);
/* Consume one complete row INCLUDING LF. A READY path is only a candidate.
 * Only EVIDENCE attests this observation. Never retain it across calls.
 * DRAINING 0 0 still requires AWAIT_EXIT, then EOF and successful waitpid.
 * INVALID is terminal. The event output is reset on every call. */
uint32_t zx_sony_worker_line(struct zx_sony_worker *,uint64_t now_ms,const char *row,size_t len,
                             const struct zx_sony_transport *,struct zx_sony_event *);
/* Bind returns 'A' once for a staged reader. Take requires ARMED and a
 * second matching observation. Drain returns zero or one byte ('D') to
 * write once, without LF. Keep BOTH pipes open,
 * pin the producer and consume remaining rows. Pause is not a drain. */
uint32_t zx_sony_worker_drain(struct zx_sony_worker *);
/* Diagnostic only: 0 inactive, 1 starting, 2 candidate, 3 rejected,
 * 4 arming, 5 armed, 6 live, 7 draining, 8 drained-await-ack,
 * 9 acknowledged, 10 failed. Does not advance or authorize the worker. */
uint32_t zx_sony_worker_phase(const struct zx_sony_worker *);
/* Consumes this state even on failure. Pass WEXITSTATUS only after clean
 * EOF and reaping the exact child, otherwise -1. Success returns 1. */
uint32_t zx_sony_worker_finish(struct zx_sony_worker *,int32_t exit_code);
#ifdef __cplusplus
}
#endif
#endif
