/* SPDX-License-Identifier: MIT */
#include "policy.h"
#include <stdio.h>
#include <string.h>

int main(void) {
    const unsigned char row[]="{\"id\":\"7\",\"name\":\"Sample\",\"artist\":\"Artist\",\"duration\":5000,\"artLocal\":true}";
    const struct zx_library_fields fields={"7","Sample","Artist",NULL,NULL,5000,1};
    unsigned char scratch[1025]={0};
    if(zx_library_row(&fields,scratch,sizeof(scratch))!=sizeof(row)-1||memcmp(scratch,row,sizeof(row)))return 4;
    uint32_t cursor[3]={0};
    if(!zx_status_cursor("1/2/3",5,cursor)||cursor[0]!=1||cursor[1]!=2||cursor[2]!=3)return 5;
    char json[768]={0};
    const struct zx_pulse pulse={"playing","complete","7","",8,1000,12,100,100,0,0,0,100,100};
    size_t split=zx_status_rows(&pulse,json,sizeof(json));
    if(!split||split>=sizeof(json)||!strstr(json,"\"running\":true")||!strstr(json+split,"\"percent\":100"))return 6;
    const char lrc[]="[00:01]A\n[00:02]B";
    if(!zx_lyric_index(lrc,strlen(lrc),json,sizeof(json))||strcmp(json,"[18000,36009]"))return 7;
    uint32_t received=0,total=0;
    if(zx_stream_parse((const unsigned char *)"50 100 0\n",9,&received,&total)!=0||received!=50||total!=100)return 8;
    const int32_t bins[]={-120,0,11};
    if(!zx_spectrum_array(json,sizeof(json),bins,3)||strcmp(json,"[-120,0,11]"))return 9;
    struct zx_quality_key memo={0};
    if(zx_quality_reuse(&memo,1,1,1,"a",1)||!zx_quality_reuse(&memo,2,1,1,"a",1))return 10;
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
