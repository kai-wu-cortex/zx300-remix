// SPDX-License-Identifier: GPL-2.0-or-later
#ifndef SONY_AUDIO_CLIENT_H
#define SONY_AUDIO_CLIENT_H
#include <stddef.h>
// Transport success is not audio success. Caller must inspect result and state.
// No request retries: a timeout may follow a command already accepted by Sony.
int sony_audio_exchange(const char *socket_path, const char *request,
                        char *response, size_t capacity, unsigned timeout_ms);
#endif
