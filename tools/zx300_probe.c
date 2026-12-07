/* SPDX-License-Identifier: MIT
 * Read-only Linux fbdev/evdev capability probe. Never changes display modes,
 * grabs input, writes mixer controls, or modifies any device file.
 */
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

static int probe_fb(const char *path)
{
    struct fb_fix_screeninfo fix;
    struct fb_var_screeninfo var;
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        printf("fb %s unavailable: %s\n", path, strerror(errno));
        return 0;
    }
    if (ioctl(fd, FBIOGET_FSCREENINFO, &fix) < 0 ||
        ioctl(fd, FBIOGET_VSCREENINFO, &var) < 0) {
        printf("fb %s query failed: %s\n", path, strerror(errno));
        close(fd);
        return 0;
    }
    printf("fb path=%s id=%.16s width=%u height=%u virtual=%ux%u bpp=%u stride=%u bytes=%u type=%u visual=%u\n",
           path, fix.id, var.xres, var.yres, var.xres_virtual, var.yres_virtual,
           var.bits_per_pixel, fix.line_length, fix.smem_len, fix.type, fix.visual);
    printf("fb offsets=%u,%u red=%u:%u green=%u:%u blue=%u:%u alpha=%u:%u\n",
           var.xoffset, var.yoffset, var.red.offset, var.red.length,
           var.green.offset, var.green.length, var.blue.offset, var.blue.length,
           var.transp.offset, var.transp.length);
    close(fd);
    return 1;
}

static void probe_input(const char *path)
{
    char name[256] = {0};
    static const int axes[] = {ABS_X, ABS_Y, ABS_MT_POSITION_X, ABS_MT_POSITION_Y};
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) {
        printf("input %s unavailable: %s\n", path, strerror(errno));
        return;
    }
    if (ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name) < 0)
        snprintf(name, sizeof(name), "unknown");
    printf("input path=%s name=%s\n", path, name);
    enum { bits_per_word = sizeof(unsigned long) * 8 };
    unsigned long supported[(ABS_MAX + bits_per_word) / bits_per_word] = {0};
    if (ioctl(fd, EVIOCGBIT(EV_ABS, sizeof(supported)), supported) < 0) {
        close(fd);
        return;
    }
    for (unsigned i = 0; i < sizeof(axes) / sizeof(axes[0]); i++) {
        if (!(supported[axes[i] / bits_per_word] & (1UL << (axes[i] % bits_per_word))))
            continue;
        struct input_absinfo info;
        if (ioctl(fd, EVIOCGABS(axes[i]), &info) == 0)
            printf("  axis=%d min=%d max=%d value=%d fuzz=%d flat=%d resolution=%d\n",
                   axes[i], info.minimum, info.maximum, info.value,
                   info.fuzz, info.flat, info.resolution);
    }
    close(fd);
}

int main(void)
{
    glob_t inputs = {0};
    puts("zx300_probe v1; read-only; no hardware changes");
    if (!probe_fb("/dev/graphics/fb0"))
        probe_fb("/dev/fb0");
    int result = glob("/dev/input/event*", 0, NULL, &inputs);
    if (result == 0) {
        for (size_t i = 0; i < inputs.gl_pathc; i++)
            probe_input(inputs.gl_pathv[i]);
    } else {
        printf("input enumeration unavailable (glob=%d)\n", result);
    }
    globfree(&inputs);
    return 0;
}
