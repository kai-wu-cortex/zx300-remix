/* SPDX-License-Identifier: MIT
 * Development-only controller. One zeroed instance per trusted producer.
 * The owner keeps the download and mailbox alive until CLEAN, including
 * across pauses. Failure requires independent teardown verification.
 * This API never selects a song, mounts over a library or opens audio. */
#ifndef ZX_SONY_STREAM_PARENT_H
#define ZX_SONY_STREAM_PARENT_H
#include <stdbool.h>
#include "sony_diagnostics.h"
#include "rust-lite/sony_worker.h"
enum { SP_WAIT=10, SP_CLEAN, SP_FAILED };
struct sp_parent {
    struct zx_sony_worker worker;
    struct sd_diagnostic diagnostic;
    int pid, control, events, pin;
    size_t used;
    uint64_t last, drain_at, failure_at;
    bool active, ready, draining, eof, failed, killed;
    /* Cancellation revokes bind/take immediately; no D before valid READY. */
    bool stop_pending;
    bool staged, binding, armed, fixed, finalized;
    uint64_t issued;
    /* An independent local resolver may classify only the thread reported by
     * the private reader. Never accept a task number from the UI. */
    unsigned (*attribute)(uint32_t tid,uint32_t *group,uint64_t *incarnation);
    char leaf[64];
    char row[ZX_SONY_LINE_CAP];
};
struct sp_source {
    const char *song_id, *path, *announcement; /* as read by native_announced */
    int producer_pid;
    struct zx_sony_approval grant; /* independent and single-use */
};
/* Trusted host snapshot, not network/UI input. readback is zero-padded.
 * released requires the two-sample keys + PCM + low power release barrier. */
struct sp_selection {
    struct zx_sony_node readback;
    uint32_t matches, wired;
    bool released, storage_local;
};
#ifdef __linux__
#ifdef __cplusplus
extern "C" {
#endif
/* Caller owns SIGPIPE (ignored by the launcher). reader is an absolute
 * path to the trusted local helper, never a request or a catalog field. */
bool sp_start(struct sp_parent *,const char *reader,const struct sp_source *,uint64_t now);
/* No row is known yet. The staged reader refuses audio opens. Supply zero
 * entry/track/tracks/duration_ms and keep the remaining reservation immutable.
 * CANDIDATE is a path proposal only. Resolve the actual Sony model offline
 * from playback, recheck wired route and exclusive release before sp_bind.
 * ARMED alone does not permit starting. Re-read the model/route, call
 * sp_take once and dispatch synchronously only on success. */
bool sp_stage(struct sp_parent *,const char *reader,const struct sp_source *,uint64_t now);
#ifdef ZX_SONY_CATALOG_LAB
bool sp_catalog_file(struct sp_parent *,const char *,const struct sp_source *,const struct sp_selection *,uint64_t,int);
/* Single-file scan only. No PCM, keys or power controls may be held. */
bool sp_catalog(struct sp_parent *,const char *,const struct sp_source *,const struct sp_selection *,uint64_t);
#endif
bool sp_bind(struct sp_parent *,const struct sp_source *,const struct sp_selection *,uint64_t now);
bool sp_take(struct sp_parent *,const struct sp_source *,const struct sp_selection *,uint64_t now);
/* Nonblocking. Poll until SP_WAIT at each tick, with a bounded event budget.
 * For CANDIDATE get the typed proposal via zx_sony_worker_node. READY
 * belongs only to the legacy preselected flow. Neither proves playback.
 * SP_CLEAN and SP_FAILED are terminal. Pass NULL when transport is unknown. */
int sp_step(struct sp_parent *,uint64_t now,const struct zx_sony_transport *,
            struct zx_sony_event *);
bool sp_stop(struct sp_parent *,uint64_t now);
#ifdef __cplusplus
}
#endif
#endif
#endif
