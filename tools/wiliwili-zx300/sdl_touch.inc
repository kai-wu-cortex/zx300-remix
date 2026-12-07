/* ZX300 port glue, MIT. True direct-touch input for the private SDL backend. */
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <linux/input.h>
#include "../../events/SDL_touch_c.h"
#include "SDL_timer.h"
#include "SDL_hints.h"
#include "zx300_trace.h"
static int zx_touch_locked;
static int zx_touch_fd = -1;
static int zx_touch_x, zx_touch_y, zx_touch_down, zx_touch_sent, zx_touch_dropped;
static int zx_touch_min_x, zx_touch_min_y, zx_touch_range_x = 959, zx_touch_range_y = 1599;
static Uint32 zx_touch_retry;
static int zx_touch_pending_up, zx_touch_frame_motion;
static int zx_touch_mt_contact_done;
static float zx_touch_last_x, zx_touch_last_y;
/* A release must not hide the final drag from Borealis' state polling. */
static int ZX300_BeginTouchFrame(SDL_Window *window)
{
    zx_touch_frame_motion = 0;
    if (!zx_touch_pending_up) return 0;
    SDL_SendTouch(0x5a583300, 1, window, SDL_FALSE, zx_touch_last_x, zx_touch_last_y, 0);
    zx_touch_pending_up = zx_touch_sent = 0;
    return 1;
}
#define ZX_TOUCH_ID 0x5a583300
static float ZX300_Normalize(int value, int minimum, int range)
{
    float v = range > 0 ? (float)(value - minimum) / range : 0;
    return SDL_clamp(v, 0.0f, 1.0f);
}
/* Return true at contact edges: the polling UI must observe down and up in
 * separate frames, even when an entire short tap is queued by the kernel. */
static int ZX300_ConsumeTouch(SDL_Window *window, const struct input_event *e)
{
    float x, y;
    if (e->type == EV_SYN && e->code == SYN_DROPPED) {
        zx_touch_mt_contact_done = 0;
        zx_touch_dropped = 1;
        if (zx_touch_sent) SDL_SendTouch(ZX_TOUCH_ID, 1, window, SDL_FALSE, 0, 0, 0);
        zx_touch_pending_up = zx_touch_sent = zx_touch_down = 0;
        return 1;
    }
    if (zx_touch_dropped) {
        /* Never turn a partially lost gesture into a new tap. */
        if (e->type == EV_KEY && e->code == BTN_TOUCH && !e->value) zx_touch_dropped = 0;
        return 0;
    }
    /* Himax advertises ABS_X/Y but real reports contain only protocol-A MT
     * coordinates. Follow the first contact in a report, like the Qt frontend. */
    if (e->type == EV_ABS && e->code == ABS_MT_POSITION_X && !zx_touch_mt_contact_done) zx_touch_x = e->value;
    if (e->type == EV_ABS && e->code == ABS_MT_POSITION_Y && !zx_touch_mt_contact_done) zx_touch_y = e->value;
    if (e->type == EV_SYN && e->code == SYN_MT_REPORT) zx_touch_mt_contact_done = 1;
    if (e->type == EV_ABS && e->code == ABS_X) zx_touch_x = e->value;
    if (e->type == EV_ABS && e->code == ABS_Y) zx_touch_y = e->value;
    if (e->type == EV_KEY && e->code == BTN_TOUCH) zx_touch_down = !!e->value;
    if (e->type != EV_SYN || e->code != SYN_REPORT) return 0;
    zx_touch_mt_contact_done = 0;
    if(zx_touch_down!=zx_touch_sent)zx_diag_log("touch",0,"edge=%d raw=%d,%d range=%d,%d",zx_touch_down,zx_touch_x,zx_touch_y,zx_touch_range_x,zx_touch_range_y);
    x = ZX300_Normalize(zx_touch_x, zx_touch_min_x, zx_touch_range_x);
    y = ZX300_Normalize(zx_touch_y, zx_touch_min_y, zx_touch_range_y);
    if (!zx_touch_down && zx_touch_sent &&
        (zx_touch_frame_motion || x != zx_touch_last_x || y != zx_touch_last_y)) {
        SDL_SendTouchMotion(ZX_TOUCH_ID, 1, window, x, y, 1);
        zx_touch_last_x = x; zx_touch_last_y = y;
        zx_touch_pending_up = 1;
        return 1;
    }
    if (zx_touch_down != zx_touch_sent) {
        SDL_SendTouch(ZX_TOUCH_ID, 1, window, zx_touch_down ? SDL_TRUE : SDL_FALSE, x, y, zx_touch_down ? 1 : 0);
        zx_touch_last_x = x; zx_touch_last_y = y;
        zx_touch_sent = zx_touch_down;
        return 1;
    }
    if (zx_touch_down && (x != zx_touch_last_x || y != zx_touch_last_y)) {
        SDL_SendTouchMotion(ZX_TOUCH_ID, 1, window, x, y, 1);
        zx_touch_last_x = x; zx_touch_last_y = y;
        zx_touch_frame_motion = 1;
    }
    return 0;
}
static int ZX300_OpenTouch(void)
{
    int i;
    for (i = 0; i < 32; ++i) {
        char path[64]; struct input_absinfo x, y;
        unsigned char keys[(KEY_MAX + 8) / 8] = {0};
        int fd;
        SDL_snprintf(path, sizeof(path), "/dev/input/event%d", i);
        fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(keys)), keys) < 0 ||
            !(keys[BTN_TOUCH / 8] & (1 << (BTN_TOUCH % 8))) ||
            ((ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &x) || ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &y)) &&
             (ioctl(fd, EVIOCGABS(ABS_X), &x) || ioctl(fd, EVIOCGABS(ABS_Y), &y))) ||
            x.maximum <= x.minimum || y.maximum <= y.minimum || ioctl(fd, EVIOCGRAB, 1)) {
            close(fd); continue;
        }
        zx_touch_min_x = x.minimum; zx_touch_range_x = x.maximum - x.minimum;
        zx_touch_min_y = y.minimum; zx_touch_range_y = y.maximum - y.minimum;
        zx_touch_x = x.value; zx_touch_y = y.value;
        SDL_memset(keys, 0, sizeof(keys));
        ioctl(fd, EVIOCGKEY(sizeof(keys)), keys);
        zx_touch_dropped = !!(keys[BTN_TOUCH / 8] & (1 << (BTN_TOUCH % 8)));
        if (SDL_AddTouch(ZX_TOUCH_ID, SDL_TOUCH_DEVICE_DIRECT, "ZX300 touchscreen") < 0) { close(fd); return -1; }
        SDL_Log("ZX300 direct touch: %s, range %d x %d", path, zx_touch_range_x, zx_touch_range_y);
        return fd;
    }
    return -1;
}
void ZX300_QuitTouch(void)
{
    if (zx_touch_fd >= 0) { ioctl(zx_touch_fd, EVIOCGRAB, 0); close(zx_touch_fd); SDL_DelTouch(ZX_TOUCH_ID); }
    zx_touch_locked = zx_touch_mt_contact_done = 0;
    zx_touch_fd = -1; zx_touch_pending_up = zx_touch_frame_motion = zx_touch_sent = zx_touch_down = zx_touch_dropped = 0;
}
static void ZX300_PumpTouch(_THIS)
{
    struct input_event e; int budget = 256; ssize_t n;
    SDL_Window *window = _this->windows;
    if (!SDL_getenv("ZX300_FBDEV_WINDOW") || !window) return;
    if (zx_touch_fd < 0) {
        Uint32 now = SDL_GetTicks();
        if (zx_touch_retry && (Sint32)(now - zx_touch_retry) < 0) return;
        zx_touch_retry = now + 1000; zx_touch_fd = ZX300_OpenTouch();
    }
    if (zx_touch_fd < 0) return;
    if (SDL_GetHintBoolean("ZX300_TOUCH_LOCKED", SDL_FALSE)) {
        if (!zx_touch_locked) {
            if (zx_touch_sent) SDL_SendTouch(ZX_TOUCH_ID, 1, window, SDL_FALSE, zx_touch_last_x, zx_touch_last_y, 0);
            zx_touch_sent = zx_touch_pending_up = zx_touch_down = 0;
        }
        zx_touch_locked = 1;
        while (budget-- > 0 && read(zx_touch_fd, &e, sizeof(e)) == sizeof(e)) {}
        return;
    }
    if (zx_touch_locked) {
        unsigned char keys[(KEY_MAX + 8) / 8] = {0};
        ioctl(zx_touch_fd, EVIOCGKEY(sizeof(keys)), keys);
        zx_touch_dropped = !!(keys[BTN_TOUCH / 8] & (1 << (BTN_TOUCH % 8)));
        zx_touch_locked = 0;
    }
    if (ZX300_BeginTouchFrame(window)) return;
    while (budget-- > 0) {
        n = read(zx_touch_fd, &e, sizeof(e));
        if (n != sizeof(e)) {
            if (!n || (n < 0 && errno != EAGAIN && errno != EINTR)) {
                if (zx_touch_sent) SDL_SendTouch(ZX_TOUCH_ID, 1, window, SDL_FALSE, 0, 0, 0);
                ZX300_QuitTouch();
            }
            break;
        }
        if (ZX300_ConsumeTouch(window, &e)) break;
    }
}
