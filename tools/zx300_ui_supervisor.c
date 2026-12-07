/* SPDX-License-Identifier: MIT
 * Bounded, RAM-only ZX300 bring-up. Owns cleanup independently of Rockbox.
 * No firmware, mount, NVP or boot configuration writes.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define ROOT "/tmp/zx300-ui"
#define LED "/sys/class/leds/lcd-backlight/brightness"
struct process { int pid; unsigned long long start; char state; bool resume, ui; };
static struct process procs[1024];
static unsigned count;
static volatile sig_atomic_t interrupted;

static void stop_requested(int sig) { (void)sig; interrupted = 1; }

static bool process_info(int pid, unsigned long long *start, char *state)
{
    char path[64], line[4096];
    snprintf(path, sizeof(path), "/proc/%d/stat", pid);
    FILE *f = fopen(path, "r");
    if (!f) return false;
    char *ok = fgets(line, sizeof(line), f);
    fclose(f);
    if (!ok) return false;
    char *end = strrchr(line, ')'), *save = NULL;
    if (!end) return false;
    char *part = strtok_r(end + 2, " ", &save);
    for (int field = 3; part; field++, part = strtok_r(NULL, " ", &save)) {
        if (field == 3) *state = *part;
        if (field == 22) { *start = strtoull(part, NULL, 10); return true; }
    }
    return false;
}

static int inventory(void)
{
    DIR *dir = opendir("/proc");
    if (!dir) return -1;
    struct dirent *e;
    while ((e = readdir(dir))) {
        char *end; long pid = strtol(e->d_name, &end, 10);
        if (*end || pid <= 1 || pid == getpid()) continue;
        if (count == sizeof(procs)/sizeof(procs[0])) { closedir(dir); return -1; }
        struct process *p = &procs[count];
        p->pid = (int)pid;
        if (!process_info(p->pid, &p->start, &p->state)) continue;
        char path[64], cmd[512] = {0};
        snprintf(path, sizeof(path), "/proc/%d/cmdline", p->pid);
        int fd = open(path, O_RDONLY);
        if (fd >= 0) {
            ssize_t n = read(fd, cmd, sizeof(cmd)-1);
            if (n < 0) cmd[0] = 0;
            close(fd);
        }
        const char *base = strrchr(cmd, '/'); base = base ? base + 1 : cmd;
        p->ui = !strcmp(base, "HgrmMediaPlayerApp") ||
                !strcmp(cmd, "/system/vendor/unknown321/bin/wampy") ||
                !strcmp(cmd, "/system/vendor/unknown321/bin/wampy.zx300-original");
        count++;
    }
    closedir(dir);
    return 0;
}

static bool same_process(struct process *p)
{
    unsigned long long start; char state;
    return process_info(p->pid, &start, &state) && start == p->start;
}

static void resume_processes(void)
{
    FILE *f = fopen(ROOT "/frozen", "r");
    int pid;
    if (f) {
        while (fscanf(f, "%d", &pid) == 1)
            for (unsigned i = 0; i < count; i++)
                if (procs[i].pid == pid && procs[i].state != 'T' && procs[i].state != 't')
                    procs[i].resume = true;
        fclose(f);
    }
    /* Framework first, UI last. Never signal a reused PID or an already
     * stopped process that we did not stop ourselves. */
    for (int ui = 0; ui <= 1; ui++)
        for (unsigned i = 0; i < count; i++) {
            struct process *p = &procs[i];
            if (p->resume && p->ui == (bool)ui && same_process(p)) {
                int result = kill(p->pid, SIGCONT);
                printf("resume pid=%d result=%d\n", p->pid, result);
            }
        }
}

static int mixer(const char *action, const char *file)
{
    pid_t child = fork();
    if (child < 0) return -1;
    if (!child) {
        execl("/bin/alsactl", "alsactl", "-I", "-f", file, action, "0", NULL);
        _exit(127);
    }
    int status;
    for (int tick = 0; tick < 80; tick++) {
        pid_t got = waitpid(child, &status, WNOHANG);
        if (got == child) return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
        if (got < 0 && errno != EINTR) return -1;
        usleep(100000);
    }
    /* A driver ioctl can block in uninterruptible sleep. Do not let that
     * keep the supervisor from resuming the original UI. */
    kill(child, SIGKILL);
    fprintf(stderr, "alsactl %s exceeded 8 seconds (pid=%d)\n", action, child);
    return -1;
}

static int brightness(void)
{
    int n = -1; FILE *f = fopen(LED, "r");
    if (f) { if (fscanf(f, "%d", &n) != 1) n = -1; fclose(f); }
    return n;
}

/* Release the PAN controller before Sony clients are resumed. */
static void stop_network(void)
{
    const char *ctl = "/system/vendor/rockbox-zx300/network/networkctl.sh";
    if (access(ctl, R_OK)) return;
    pid_t pid = fork();
    if (!pid) {
        execl("/system/xbin/busybox", "busybox", "sh", ctl, "suspend", NULL);
        _exit(127);
    }
    if (pid < 0) return;
    int status;
    for (int i = 0; i < 100; ++i) {
        if (waitpid(pid, &status, WNOHANG) == pid) {
            printf("network cleanup status=%d\n", status);
            return;
        }
        usleep(100000);
    }
    kill(pid, SIGKILL);
    fprintf(stderr, "network cleanup timeout; network watchdog remains active\n");
}

static bool write_bytes(const char *path, const void *data, size_t size)
{
    FILE *f = fopen(path, "wb");
    if (!f) return false;
    bool ok = fwrite(data, 1, size, f) == size;
    return fclose(f) == 0 && ok;
}

static void capture(int fd, unsigned char *fb, size_t size, const char *path)
{
    struct fb_var_screeninfo v;
    if (ioctl(fd, FBIOGET_VSCREENINFO, &v)) return;
    size_t offset = (size_t)v.yoffset * 1920 + v.xoffset * 4;
    if (offset + 1920 * 800 <= size)
        printf("capture %s ok=%d\n", path, write_bytes(path, fb + offset, 1920 * 800));
}

int main(int argc, char **argv)
{
    bool interactive = argc > 1 && !strcmp(argv[1], "--interactive");
    unsigned seconds = interactive ? 0 : argc > 1 ? (unsigned)strtoul(argv[1], NULL, 10) : 8;
    bool self_test = argc > 2 && !strcmp(argv[2], "--self-test");
    if ((!interactive && (seconds < 2 || seconds > 60)) || geteuid() != 0) return 2;
    int lock = open("/tmp/zx300-supervisor.lock", O_CREAT | O_RDWR | O_CLOEXEC, 0600);
    if (lock < 0 || flock(lock, LOCK_EX | LOCK_NB)) return 2;
    setvbuf(stdout, NULL, _IOLBF, 0);
    signal(SIGHUP, SIG_IGN);
    signal(SIGTERM, stop_requested); signal(SIGINT, stop_requested);
    char cmdline[2048] = {0};
    FILE *f = fopen("/proc/cmdline", "r");
    if (!f) return 2;
    char *read_ok = fgets(cmdline, sizeof(cmdline), f); fclose(f);
    if (!read_ok) return 2;
    if (!strstr(cmdline, "icx_pm_helper.icx_modelid=0x23000004 ")) {
        fprintf(stderr, "supervisor is restricted to the verified ZX300A\n"); return 2;
    }
    if (inventory() || brightness() < 0) return 2;
    int light = brightness();
    if (interactive && light == 0) light = 153;
    int fd = open("/dev/graphics/fb0", O_RDWR);
    struct fb_fix_screeninfo fix;
    struct fb_var_screeninfo var;
    if (fd < 0 || ioctl(fd, FBIOGET_FSCREENINFO, &fix) ||
        ioctl(fd, FBIOGET_VSCREENINFO, &var) || var.xres != 480 || var.yres != 800 ||
        var.bits_per_pixel != 32 || fix.line_length != 1920 ||
        fix.smem_len < 1920 * 800 || fix.smem_len > 16 * 1024 * 1024) return 2;
    unsigned char *fb = mmap(NULL, fix.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    unsigned char *saved = malloc(fix.smem_len);
    if (fb == MAP_FAILED || !saved) return 2;
    if (mixer("store", ROOT "/mixer-before.state")) return 2;
    f = fopen(ROOT "/frozen", "w");
    if (!f) return 2;
    fclose(f);
    for (unsigned i = 0; i < count; i++) {
        struct process *p = &procs[i];
        if (p->ui && p->state != 'T' && p->state != 't' && same_process(p)) {
            p->resume = true;
            printf("pause UI pid=%d result=%d\n", p->pid, kill(p->pid, SIGSTOP));
        }
    }
    usleep(100000);
    memcpy(saved, fb, fix.smem_len);
    int output = open(ROOT "/rockbox.log", O_WRONLY | O_CREAT | O_TRUNC, 0600);
    pid_t child = output >= 0 ? fork() : -1;
    if (!child) {
        dup2(output, STDOUT_FILENO); dup2(output, STDERR_FILENO); close(output);
        setenv("ZX300_FREEZE_LOG", ROOT "/frozen", 1);
        setenv("ICX_MODEL_ID", "0x23000004", 1);
        if (self_test) execl("/bin/sh", "sh", "-c", "exit 7", NULL);
        else execl(ROOT "/rockbox.sony", "rockbox.sony", NULL);
        _exit(127);
    }
    if (output >= 0) close(output);
    int status = -1; bool exited = child < 0;
    printf("child=%d limit=%u seconds self_test=%d\n", child, seconds, self_test);
    for (unsigned ticks = 0; child > 0 && (interactive || ticks < seconds * 10) && !interrupted; ticks++) {
        if (waitpid(child, &status, WNOHANG) == child) { exited = true; break; }
        if (!interactive && ticks && ticks % 20 == 0) capture(fd, fb, fix.smem_len, ROOT "/screen.bgra");
        usleep(100000);
    }
    if (child > 0 && !exited) {
        if (!interactive) capture(fd, fb, fix.smem_len, ROOT "/screen.bgra");
        kill(child, SIGTERM);
        for (int i = 0; i < 20; i++) {
            if (waitpid(child, &status, WNOHANG) == child) { exited = true; break; }
            usleep(100000);
        }
        if (!exited) {
            kill(child, SIGKILL);
            for (int i = 0; i < 20; i++) {
                if (waitpid(child, &status, WNOHANG) == child) { exited = true; break; }
                usleep(100000);
            }
            if (!exited) fprintf(stderr, "child not reaped after SIGKILL; retaining runtime files\n");
        }
    }
    printf("child wait status=%d\n", status);
    stop_network();
    int restored = mixer("restore", ROOT "/mixer-before.state");
    memcpy(fb, saved, fix.smem_len);
    bool pixels_restored = memcmp(fb, saved, fix.smem_len) == 0;
    int pan = ioctl(fd, FBIOPAN_DISPLAY, &var);
    f = fopen(LED, "w");
    if (f) { fprintf(f, "%d\n", light); fclose(f); }
    printf("restore mixer=%d framebuffer_pan=%d pixels_match=%d brightness=%d\n",
           restored, pan, pixels_restored, brightness());
    (void)mixer("store", ROOT "/mixer-after.state");
    resume_processes();
    munmap(fb, fix.smem_len); free(saved); close(fd);
    puts("supervisor cleanup complete");
    return !exited ? 75 : restored || pan || !pixels_restored ? 1 : 0;
}
