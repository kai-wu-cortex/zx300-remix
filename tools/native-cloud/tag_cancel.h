/* SPDX-License-Identifier: MIT. Only the auto-save child installs a handler.
 * Writers may abandon a staging file, never an atomic publication. */
#ifndef ZX300_TAG_CANCEL_H
#define ZX300_TAG_CANCEL_H
#include <signal.h>
static volatile sig_atomic_t zx_tag_cancel_requested;
#endif
