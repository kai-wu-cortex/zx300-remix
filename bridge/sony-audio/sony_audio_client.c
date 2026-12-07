// SPDX-License-Identifier: GPL-2.0-or-later
#define _POSIX_C_SOURCE 200809L
#include "sony_audio_client.h"
#include <sys/socket.h>
#include <sys/un.h>
#include <poll.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <stdint.h>
#include <limits.h>

static int64_t milliseconds(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) return -1;
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}
static int ready(int fd, short events, int64_t end)
{
    for (;;) {
        int64_t now = milliseconds();
        if (now < 0) return -errno;
        if (now >= end) return -ETIMEDOUT;
        struct pollfd p = { fd, events, 0 };
        int result = poll(&p, 1, (int)(end - now));
        if (result < 0 && errno == EINTR) continue;
        if (result < 0) return -errno;
        if (!result) return -ETIMEDOUT;
        // POLLHUP may accompany unread final response bytes.
        if (p.revents & (events | POLLHUP)) return 0;
        return -EIO;
    }
}
int sony_audio_exchange(const char *path, const char *request,
                        char *response, size_t capacity, unsigned timeout_ms)
{
    struct sockaddr_un address;
    if (!path || !request || !response || capacity < 2 || !timeout_ms || timeout_ms > 60000)
        return -EINVAL;
    response[0] = 0;
    size_t n = strlen(request);
    if (!n || n > 4095 || strchr(request, '\n') || strchr(request, '\r') ||
        strlen(path) >= sizeof(address.sun_path)) return -EINVAL;
    int64_t end = milliseconds();
    if (end < 0) return -errno;
    end += timeout_ms;
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return -errno;
    int result = 0;
    if (fcntl(fd, F_SETFD, FD_CLOEXEC) < 0 || fcntl(fd, F_SETFL, O_NONBLOCK) < 0) {
        result = -errno; goto done;
    }
#ifdef SO_NOSIGPIPE
    int one = 1;
    if (setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one)) < 0) {
        result = -errno; goto done;
    }
#endif
    memset(&address, 0, sizeof(address)); address.sun_family = AF_UNIX;
    memcpy(address.sun_path, path, strlen(path) + 1);
    if (connect(fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
        if (errno != EINPROGRESS && errno != EAGAIN) { result = -errno; goto done; }
        if ((result = ready(fd, POLLOUT, end))) goto done;
        int error = 0; socklen_t length = sizeof(error);
        if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &length) < 0) {
            result = -errno; goto done;
        }
        if (error) { result = -error; goto done; }
    }
    char line[4096]; memcpy(line, request, n); line[n++] = '\n';
    for (size_t sent = 0; sent < n;) {
        if ((result = ready(fd, POLLOUT, end))) goto done;
#ifdef MSG_NOSIGNAL
        ssize_t count = send(fd, line + sent, n - sent, MSG_NOSIGNAL);
#else
        ssize_t count = send(fd, line + sent, n - sent, 0);
#endif
        if (count < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (count <= 0) { result = count < 0 ? -errno : -EPIPE; goto done; }
        sent += (size_t)count;
    }
    for (size_t used = 0;;) {
        if (used == capacity - 1) { result = -EMSGSIZE; goto done; }
        if ((result = ready(fd, POLLIN, end))) goto done;
        ssize_t count = recv(fd, response + used, capacity - used - 1, 0);
        if (count < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (count <= 0) { result = count < 0 ? -errno : -EPROTO; goto done; }
        if (memchr(response + used, 0, (size_t)count)) { result = -EPROTO; goto done; }
        used += (size_t)count; response[used] = 0;
        char *nl = memchr(response, '\n', used);
        if (nl) { *nl = 0; break; }
    }
done:
    close(fd);
    if (result) response[0] = 0;
    return result;
}
#ifdef SONY_AUDIO_CLIENT_MAIN
int main(int argc, char **argv)
{
    if (argc != 3) {
        fprintf(stderr, "usage: sony-audio-client SOCKET JSON_REQUEST\n"); return 2;
    }
    char reply[32768];
    int result = sony_audio_exchange(argv[1], argv[2], reply, sizeof(reply), 1200);
    if (result) { fprintf(stderr, "transport: %s\n", strerror(-result)); return 1; }
    puts(reply); return 0;
}
#endif
