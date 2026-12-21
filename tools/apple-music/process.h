/* SPDX-License-Identifier: MIT
 * One cancellable, nonblocking worker. Only the child opens a network socket.
 * The Apple signing key and developer token never enter the UI or launcher.
 */
#pragma once
#include "token_path.h"

/* Presence only. The worker owns the credential checks and request. */
static bool apple_configured(void) {
    return access(APPLE_TOKEN_FILE, R_OK) == 0;
}

struct apple_process {
    pid_t pid;
    int fd;
    unsigned char *bytes;
    size_t size, limit;
    uint64_t deadline;
};

static void apple_stop(struct apple_process *p) {
    if (p->pid > 1) native_cancel_timeout(&p->pid, 0);
    if (p->bytes) {
        close(p->fd);
        free(p->bytes);
    }
    *p = (struct apple_process){0};
}

static bool apple_start(struct apple_process *p, const char *store,
                        const char *kind, const char *arg) {
    bool image = store == NULL;
    if (p->pid) return false;
    int ends[2];
    if (pipe2(ends, O_CLOEXEC)) return false;
    size_t limit = (image ? 96 : 64) * 1024;
    unsigned char *bytes = malloc(limit + 1);
    if (!bytes || fcntl(ends[0], F_SETFL, O_NONBLOCK) < 0) {
        free(bytes); close(ends[0]); close(ends[1]); return false;
    }
    pid_t pid = fork();
    if (!pid) {
        close(ends[0]);
        int nullfd = open("/dev/null", O_RDWR | O_CLOEXEC);
        if (nullfd < 0 || dup2(nullfd, 0) < 0 || dup2(nullfd, 2) < 0 ||
            dup2(ends[1], 1) < 0) _exit(126);
        if (image)
            execl(BASE "/network/cloud-music", "cloud-music", "apple-art", arg, NULL);
        else
            execl("/system/xbin/busybox", "busybox", "sh", BASE "/network/worker.sh",
                  "apple-catalog", store, kind, arg, NULL);
        _exit(127);
    }
    close(ends[1]);
    if (pid < 0) { close(ends[0]); free(bytes); return false; }
    *p = (struct apple_process){pid, ends[0], bytes, 0, limit, now() + (image ? 11000 : 22000)};
    return true;
}

/* 0 pending, 1 successful, -1 worker error, -2 deadline. A structured
 * request failure may provide a useful error code even with exit status 1. */
static int apple_read(struct apple_process *p) {
    if (now() >= p->deadline) return -2;
    for (;;) {
        ssize_t n = read(p->fd, p->bytes + p->size, p->limit + 1 - p->size);
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) return 0;
        if (n < 0) return -1;
        if (!n) break;
        p->size += (size_t)n;
        if (p->size > p->limit) { p->size = 0; return -1; }
    }
    int status;
    pid_t rc = native_poll_child(p->pid, &status);
    if (!rc) return 0;
    p->pid = 0;
    return rc > 0 && WIFEXITED(status) && !WEXITSTATUS(status) ? 1 : -1;
}
