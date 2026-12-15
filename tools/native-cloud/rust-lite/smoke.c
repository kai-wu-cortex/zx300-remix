/* SPDX-License-Identifier: MIT */
#include "policy.h"
#include <stdio.h>
#include <string.h>

int main(void) {
    const unsigned char row[]="{\"id\":\"7\",\"name\":\"Sample\",\"artist\":\"Artist\",\"duration\":5000,\"artLocal\":true}";
    unsigned char packed[sizeof(row)], restored[sizeof(row)-1];
    size_t size=zx_catalog_lz4(row,sizeof(row)-1,packed,sizeof(packed),0);
    if(!size||size+3>=sizeof(row)-1||
       zx_catalog_lz4(packed,size,restored,sizeof(restored),1)!=sizeof(restored)||
       memcmp(row,restored,sizeof(restored)))return 3;
    float ring[800]={0};
    for(int i=0;i<800;i+=50)ring[i]=1;
    if(zx_rust_tempo(ring,800,934)!=120)return 2;
    const unsigned char high[] = "MemFree: 80000 kB\nMemAvailable: 90000 kB\nDirty: 0 kB\n";
    const unsigned char low[] = "MemFree: 4000 kB\nMemAvailable: 20000 kB\nDirty: 0 kB\n";
    if (zx_rust_pressure(high, sizeof(high)-1, ZX_PRESSURE_LOW | ZX_PRESSURE_UNKNOWN) != 0 ||
        zx_rust_pressure(low, sizeof(low)-1, 0) != (ZX_PRESSURE_LOW | ZX_PRESSURE_BACKOFF) ||
        zx_rust_pressure(NULL, 0, 0) != ZX_PRESSURE_UNKNOWN ||
        zx_rust_pressure(NULL, 0, ZX_PRESSURE_LOW) != (ZX_PRESSURE_LOW | ZX_PRESSURE_UNKNOWN) ||
        zx_rust_prefetch(0, 100, 100, 1, 190000, 200000, 0) != 0 ||
        zx_rust_prefetch(ZX_PRESSURE_LOW, 50507983, 50507983, 1, 12000, 257909, 0) != 0 ||
        zx_rust_prefetch(0, 50507983, 49500000, 0, 235000, 257909, 0) != 0 ||
        zx_rust_prefetch(ZX_PRESSURE_BACKOFF, 100, 100, 1, 12000, 200000, 0) == 0 ||
        zx_rust_prefetch(ZX_PRESSURE_WRITE_BUSY, 100, 100, 1, 12000, 200000, 0) == 0)
        return 1;
    puts("RUST_ARM_SMOKE_OK");
    return 0;
}
