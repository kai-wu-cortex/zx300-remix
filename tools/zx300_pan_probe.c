/* SPDX-License-Identifier: MIT
 * Capability probe; no radio init, pairing, service restart or route writes.
 * --tap-smoke creates a DOWN, nonpersistent TAP and closes it immediately.
 * Does not call any profile init: Sony already owns the fixed HAL sockets.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/if_tun.h>
#include <net/if.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    int smoke = argc == 2 && !strcmp(argv[1], "--tap-smoke");
    if (argc > 2 || (argc == 2 && !smoke)) return 2;
    setbuf(stdout, NULL);
    alarm(8);
    int fd = socket(AF_BLUETOOTH, SOCK_SEQPACKET, 0 /* L2CAP */);
    int err = fd < 0 ? errno : 0;
    printf("kernel_l2cap_socket=%s errno=%d\n", fd < 0 ? "unavailable" : "available", err);
    if (fd >= 0) close(fd);

    const char *node = "/dev/tun";
    fd = open(node, O_RDWR | O_CLOEXEC);
    if (fd < 0 && errno == ENOENT) {
        node = "/dev/net/tun";
        fd = open(node, O_RDWR | O_CLOEXEC);
    }
    if (fd < 0) printf("tun_open=failed errno=%d\n", errno);
    else {
        unsigned features = 0;
        int rc = ioctl(fd, TUNGETFEATURES, &features);
        printf("tun_node=%s features_rc=%d tap_feature=%d errno=%d\n",
               node, rc, rc == 0 && !!(features & IFF_TAP), rc < 0 ? errno : 0);
        if (smoke) {
            struct ifreq req;
            memset(&req, 0, sizeof(req));
            /* Kernel selects a free name, never attach an existing interface. */
            strcpy(req.ifr_name, "zxpan%d");
            req.ifr_flags = IFF_TAP | IFF_NO_PI | IFF_TUN_EXCL;
            rc = ioctl(fd, TUNSETIFF, &req);
            printf("tap_create=%s name=%s errno=%d\n",
                   rc == 0 ? "ok" : "failed", rc == 0 ? req.ifr_name : "none",
                   rc < 0 ? errno : 0);
            close(fd); fd = -1;
            if (rc == 0)
                printf("tap_removed_after_close=%d\n", if_nametoindex(req.ifr_name) == 0);
        }
        if (fd >= 0) close(fd);
    }

    void *lib = dlopen("/system/lib/libbluetooth.blueangel.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) { printf("hal_load=failed %s\n", dlerror()); return 1; }
    const char *names[] = {"btif_pan_get_interface", "btif_sock_get_interface",
                          "btif_l2cap_get_interface", "bluetooth__get_bluetooth_interface"};
    for (unsigned i = 0; i < sizeof(names)/sizeof(names[0]); ++i)
        printf("symbol_%s=%s\n", names[i], dlsym(lib, names[i]) ? "present" : "absent");
    const uint32_t *(*get_table)(void) = dlsym(lib, "btif_l2cap_get_interface");
    if (get_table && sizeof(void *) == 4) {
        const uint32_t *table = get_table();
        if (table) printf("l2cap_table_bytes=%u (table only; no init called)\n", table[0]);
    }
    puts("Profile symbol absence is not a verdict on private daemon internals.");
    puts("No PAN handshake, IP connectivity or music playback tested by this probe.");
    dlclose(lib);
    return 0;
}
