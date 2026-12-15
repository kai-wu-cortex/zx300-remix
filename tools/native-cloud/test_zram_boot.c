/* SPDX-License-Identifier: MIT. Simulated sysfs only. No real device or swap calls. */
#define _GNU_SOURCE
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdbool.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#define ZX300_ZRAM_TEST
#define ZROOT "."
static int zram_lstat(const char *,struct stat *);
static bool zram_allocate(void);
static bool zram_applet(const char *);
#include "zram_boot.h"

#define HEADER "Filename\tType\tSize\tUsed\tPriority\n"
#define ACTIVE HEADER ZNODE " partition 524284 0 -1\n"
static unsigned writes,formats,enables,failure;
static int zram_lstat(const char *name,struct stat *st){
    assert(!strcmp(name,ZNODE));
    st->st_mode=failure==1?S_IFREG:S_IFBLK;
    st->st_rdev=makedev(253,0);
    return 0;
}
static void put(const char *path,const char *data){
    FILE *f=fopen(path,"w");assert(f);
    assert(fputs(data,f)>=0 && fclose(f)==0);
}
static bool zram_allocate(void){
    writes++;
    put(ZSYS "/disksize",failure==3?"1024\n":ZBYTES "\n");
    put(ZSYS "/initstate","1\n");
    if(failure==4)put(ZSWAPS,ACTIVE);
    if(failure==5)put(ZSYS "/orig_data_size","4096\n");
    return failure!=2;
}
static bool zram_applet(const char *op){
    if(!strcmp(op,"mkswap")){formats++;return failure!=6;}
    assert(!strcmp(op,"swapon") && formats==1);
    enables++;
    if(failure!=8)put(ZSWAPS,ACTIVE);
    return failure!=7;
}
static void fresh(unsigned fail){
    writes=formats=enables=0;failure=fail;
    put(ZSYS "/dev","253:0\n");
    put(ZSYS "/initstate","0\n");
    put(ZSYS "/disksize","0\n");
    put(ZSYS "/orig_data_size","0\n");
    put(ZSWAPS,HEADER);
}
static void skip(const char *status){
    assert(!strcmp(zram_boot(),status) && !writes && !formats && !enables);
}
int main(void){
    char tmp[]="./zram-test-XXXXXX";
    assert(mkdtemp(tmp) && !chdir(tmp));
    const char *dirs[]={"./proc","./sys","./sys/block",ZSYS,ZSYS "/holders",
                        "./data","./data/rockbox-zx300"};
    for(size_t i=0;i<sizeof(dirs)/sizeof(*dirs);i++)assert(!mkdir(dirs[i],0700));
    fresh(0);
    put(ZDISABLE,"");skip("disabled");assert(!unlink(ZDISABLE));
    put(ZSWAPS,ACTIVE);skip("already-active");
    const char *skip_reason="in-use-or-unavailable";
    put(ZSWAPS,HEADER "/dev/other partition 10 0 -1\n");skip(skip_reason);
    put(ZSWAPS,"");skip(skip_reason);
    assert(!unlink(ZSWAPS));skip(skip_reason);
    fresh(0);put(ZSYS "/dev","8:0\n");skip(skip_reason);
    fresh(0);put(ZSYS "/holders/dm","");skip(skip_reason);assert(!unlink(ZSYS "/holders/dm"));
    fresh(0);put(ZSYS "/disksize",ZBYTES "\n");skip(skip_reason);
    fresh(0);put(ZSYS "/initstate","1\n");skip(skip_reason);
    fresh(0);put(ZSYS "/orig_data_size","8192\n");skip(skip_reason);
    fresh(1);skip(skip_reason);
    for(unsigned i=2;i<=8;i++){
        fresh(i);
        assert(!strcmp(zram_boot(),i<6?"configure-failed":i==6?"mkswap-failed":"swapon-failed"));
        assert(writes==1 && formats==(i>=6) && enables==(i>=7));
        (void)zram_boot();
        assert(writes==1 && formats==(i>=6) && enables==(i>=7));
    }
    fresh(0);assert(!strcmp(zram_boot(),"enabled-512MiB"));
    assert(!strcmp(zram_boot(),"already-active"));
    assert(writes==1 && formats==1 && enables==1);
    assert(!unlink(ZSYS "/dev") && !unlink(ZSYS "/initstate") && !unlink(ZSYS "/disksize"));
    assert(!unlink(ZSYS "/orig_data_size") && !unlink(ZSWAPS));
    for(size_t i=sizeof(dirs)/sizeof(*dirs);i>0;i--)assert(!rmdir(dirs[i-1]));
    assert(!chdir("..") && !rmdir(tmp));
    puts("ZRAM_BOOT_GUARDS_OK");
    return 0;
}
