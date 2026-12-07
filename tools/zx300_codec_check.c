/* SPDX-License-Identifier: MIT
 * Verify hosted codec loading only. Never calls codec_main(), audio, input,
 * framebuffer, or any Sony service. Intended for a temporary directory.
 */
#include <dirent.h>
#include <dlfcn.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>

int main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "usage: zx300-codec-check CODEC_DIRECTORY\n");
        return 2;
    }
    DIR *dir = opendir(argv[1]);
    if (!dir) { perror("opendir"); return 2; }
    unsigned checked = 0, failed = 0;
    struct dirent *entry;
    while ((entry = readdir(dir))) {
        size_t length = strlen(entry->d_name);
        if (length < 6 || strcmp(entry->d_name + length - 6, ".codec"))
            continue;
        char path[PATH_MAX];
        int n = snprintf(path, sizeof(path), "%s/%s", argv[1], entry->d_name);
        if (n < 0 || (size_t)n >= sizeof(path)) { failed++; continue; }
        checked++;
        void *handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
        if (!handle) {
            printf("FAIL %s: %s\n", entry->d_name, dlerror());
            failed++;
            continue;
        }
        void *header = dlsym(handle, "__header");
        if (!header) header = dlsym(handle, "___header");
        if (!header) {
            printf("FAIL %s: codec header missing\n", entry->d_name);
            failed++;
        } else {
            printf("OK %s\n", entry->d_name);
        }
        dlclose(handle);
    }
    closedir(dir);
    printf("checked=%u failed=%u; no decoding or hardware access\n", checked, failed);
    return checked && !failed ? 0 : 1;
}
