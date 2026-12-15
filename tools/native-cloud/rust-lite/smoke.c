/* SPDX-License-Identifier: MIT */
#include "policy.h"
#include <stdio.h>

int main(void) {
    float ring[800]={0};
    for(int i=0;i<800;i+=50)ring[i]=1;
    if(zx_rust_tempo(ring,800,934)!=120)return 2;
    const unsigned char high[] = "MemFree: 80000 kB\nMemAvailable: 90000 kB\nDirty: 0 kB\n";
    const unsigned char low[] = "MemFree: 4000 kB\nMemAvailable: 20000 kB\nDirty: 0 kB\n";
    if (zx_rust_pressure(high, sizeof(high)-1, ZX_PRESSURE_LOW | ZX_PRESSURE_UNKNOWN) != 0 ||
        zx_rust_pressure(low, sizeof(low)-1, 0) != ZX_PRESSURE_LOW ||
        zx_rust_pressure(NULL, 0, 0) != (ZX_PRESSURE_LOW | ZX_PRESSURE_UNKNOWN) ||
        zx_rust_prefetch(0, 100, 100, 1, 190000, 200000, 0) != 0 ||
        zx_rust_prefetch(0, ZX_LARGE_TRACK_BYTES, ZX_LARGE_TRACK_BYTES, 1, 190000, 200000, 0) != 2)
        return 1;
    puts("RUST_ARM_SMOKE_OK");
    return 0;
}
