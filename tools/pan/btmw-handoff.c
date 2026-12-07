/* SPDX-License-Identifier: MIT
 * Reversible PAN handoff: expected mtkbt disconnection is not a fatal fault.
 * Patches ONLY libBtMw death callback (puts + abort), never global abort.
 * The callback is a void function registered in its BT HAL callback table.
 * Never writes the firmware library; session cleanup restores all four bytes.
 * Run only after verifying the library SHA-256 recorded in probe-patch.json.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc != 3 || geteuid() || (strcmp(argv[2], "apply") && strcmp(argv[2], "restore"))) return 2;
    char *end; long number = strtol(argv[1], &end, 10);
    if (*end || number <= 1 || number > 1000000) return 2;
    pid_t pid = (pid_t)number;
    char path[64], line[1024];
    snprintf(path, sizeof(path), "/proc/%d/cmdline", pid);
    FILE *f = fopen(path, "r");
    if (!f) return 2;
    size_t n = fread(line, 1, sizeof(line)-1, f); fclose(f); line[n] = 0;
    const char *base = strrchr(line, '/'); base = base ? base+1 : line;
    (void)base;
    /* Only the exact library and callback below are eligible. The shell owner
     * verifies the complete library SHA-256 and records PID start times. */
    f=fopen("/proc/cmdline","r");if(!f)return 2;
    int correct=fgets(line,sizeof(line),f)&&strstr(line,"icx_pm_helper.icx_modelid=0x23000004 ");fclose(f);if(!correct)return 2;
    snprintf(path, sizeof(path), "/proc/%d/stat", pid);
    f = fopen(path, "r"); if (!f) return 2;
    char *read_ok = fgets(line, sizeof(line), f); fclose(f);
    end = read_ok ? strrchr(line, ')') : NULL;
    if (!end || end[2] == 'T' || end[2] == 't') return 2;
    snprintf(path, sizeof(path), "/proc/%d/maps", pid);
    f = fopen(path, "r"); if (!f) return 2;
    unsigned long mapped = 0;
    while (fgets(line, sizeof(line), f)) {
        unsigned long start, finish, offset; char mode[5];
        if (strstr(line, "/system/vendor/sony/lib/libBtMw.so") &&
            sscanf(line, "%lx-%lx %4s %lx", &start, &finish, mode, &offset) == 4 &&
            offset == 0 && strchr(mode, 'x') && finish > start+0xf5d8)
            mapped = start;
    }
    fclose(f); if (!mapped) return 2;
    if (ptrace(PTRACE_ATTACH, pid, NULL, NULL)) { perror("attach"); return 2; }
    int status = 0, result = 2;
    for (int i = 0; i < 100; i++) {
        pid_t got = waitpid(pid, &status, WNOHANG);
        if (got == pid && WIFSTOPPED(status)) break;
        if (got < 0 && errno != EINTR) goto detach;
        usleep(10000);
    }
    if (!WIFSTOPPED(status)) goto detach;
    void *address = (void *)(mapped + 0xf5c4);
    unsigned long expected = !strcmp(argv[2], "apply") ? 0x466fb580UL : 0xbf004770UL;
    unsigned long replacement = !strcmp(argv[2], "apply") ? 0xbf004770UL : 0x466fb580UL;
    errno = 0;
    long before = ptrace(PTRACE_PEEKTEXT, pid, address, NULL);
    if (!errno && (unsigned long)before == replacement) { result=0; goto detach; }
    if (errno || (unsigned long)before != expected) {
        fprintf(stderr, "Unexpected instruction at %p: %08lx\n", address, (unsigned long)before);
        goto detach;
    }
    if (ptrace(PTRACE_POKETEXT, pid, address, (void *)replacement)) { perror("write"); goto detach; }
    errno = 0;
    long after = ptrace(PTRACE_PEEKTEXT, pid, address, NULL);
    if (errno || (unsigned long)after != replacement) {
        (void)ptrace(PTRACE_POKETEXT, pid, address, (void *)expected);
        goto detach;
    }
    printf("%s pid=%d address=%p %08lx -> %08lx\n", argv[2], pid, address, expected, replacement);
    result = 0;
detach:
    if (ptrace(PTRACE_DETACH, pid, NULL, NULL)) { perror("detach"); return 3; }
    return result;
}
