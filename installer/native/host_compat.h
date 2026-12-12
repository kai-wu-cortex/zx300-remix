/* Windows 7 SP1 baseline. No device enumeration, installer state or writes. */
#ifndef RX_HOST_COMPAT_H
#define RX_HOST_COMPAT_H
#include <windows.h>
#include <wincrypt.h>

typedef struct {const wchar_t *dll;const char *names;} rx_import;
#ifdef RX_HOST_IMPORTS
#include RX_HOST_IMPORTS
#else
static const rx_import rx_required[]={{NULL,NULL}};
#endif

static int rx_client(DWORD major,DWORD minor,WORD sp,WORD arch){
    if(arch!=PROCESSOR_ARCHITECTURE_INTEL&&arch!=PROCESSOR_ARCHITECTURE_AMD64)return 81;
    if(major==6&&((minor==1&&sp>=1)||minor==2||minor==3))return 0;
    if(major==10&&minor==0)return 0;
    return 80;
}
/* Select only after rx_client accepts the system. A 32-bit Windows 10
 * installation also needs the x86 bundle. */
static int rx_use_compat_runtime(DWORD major,WORD arch){
    return major<10||arch!=PROCESSOR_ARCHITECTURE_AMD64;
}
static int rx_matrix_test(void){
    const WORD arch[]={PROCESSOR_ARCHITECTURE_INTEL,PROCESSOR_ARCHITECTURE_AMD64};
    for(unsigned i=0;i<2;i++){
        if(!rx_use_compat_runtime(6,arch[i])||rx_use_compat_runtime(10,arch[i])!=(i==0))return 88;
        if(!rx_client(6,0,2,arch[i])||!rx_client(6,1,0,arch[i])||rx_client(6,1,1,arch[i])||
           rx_client(6,2,0,arch[i])||rx_client(6,3,0,arch[i])||rx_client(10,0,0,arch[i]))return 86;
    }
    return rx_client(10,0,0,0xffff)==81?0:87;
}
static int rx_exports(void){
    wchar_t path[MAX_PATH];
    UINT n=GetSystemDirectoryW(path,MAX_PATH);
    if(!n||n>=MAX_PATH-2)return 83;
    path[n++]=L'\\';
    for(const rx_import *row=rx_required;row->dll;row++){
        size_t at=n;
        for(const wchar_t *p=row->dll;*p;p++){
            if(at>=MAX_PATH-1)return 83;
            path[at++]=*p;
        }
        path[at]=0;
        /* WOW64 redirects this x86 process to the matching system libraries.
         * Do not resolve names relative to the package or working directory. */
        HMODULE dll=LoadLibraryExW(path,NULL,LOAD_WITH_ALTERED_SEARCH_PATH);
        if(!dll)return 83;
        for(const char *name=row->names;*name;){
            LPCSTR key=name;
            if(*name=='#'){
                unsigned ordinal=0;
                for(const char *s=name+1;*s;s++)ordinal=ordinal*10u+(unsigned)(*s-'0');
                if(!ordinal||ordinal>65535){FreeLibrary(dll);return 84;}
                key=MAKEINTRESOURCEA(ordinal);
            }
            if(!GetProcAddress(dll,key)){FreeLibrary(dll);return 84;}
            while(*name)name++;
            name++;
        }
        FreeLibrary(dll);
    }
    return 0;
}
static int rx_check_host(const wchar_t *launch_dir){
    OSVERSIONINFOEXW os={0};SYSTEM_INFO cpu;HCRYPTPROV provider=0;HCRYPTHASH hash=0;
    wchar_t volume[MAX_PATH];DWORD flags=0;
    os.dwOSVersionInfoSize=sizeof(os);
    if(!GetVersionExW((OSVERSIONINFOW*)&os)||os.wProductType!=VER_NT_WORKSTATION)return 80;
    GetNativeSystemInfo(&cpu);
    int rc=rx_client(os.dwMajorVersion,os.dwMinorVersion,os.wServicePackMajor,cpu.wProcessorArchitecture);
    if(rc)return rc;
    if(!CryptAcquireContextW(&provider,NULL,NULL,PROV_RSA_AES,CRYPT_VERIFYCONTEXT))return 82;
    if(CryptCreateHash(provider,CALG_SHA_256,0,0,&hash))CryptDestroyHash(hash);
    else rc=82;
    CryptReleaseContext(provider,0);
    if(rc)return rc;
    if(launch_dir&&(!GetVolumePathNameW(launch_dir,volume,MAX_PATH)||
       !GetVolumeInformationW(volume,NULL,0,NULL,NULL,&flags,NULL,0)||!(flags&FILE_PERSISTENT_ACLS)))return 85;
    return rx_exports();
}
static const wchar_t *rx_host_message(int code){
    switch(code){
    case 0:return L"本机运行环境检查通过。尚未检查播放器、USB 驱动或固件，未执行安装。";
    case 80:return L"需要 Windows 7 SP1、8、8.1、10 或 11 桌面系统。请关闭兼容模式后重试。";
    case 81:return L"当前版本仅面向 Intel 或 AMD 的 x86 / x64 电脑。";
    case 82:return L"系统 SHA-256 加密服务不可用，无法校验安装文件。";
    case 83:return L"无法加载所需的 32 位系统组件。请检查 Windows 组件是否完整。";
    case 84:return L"系统组件缺少程序所需接口。请检查系统版本和更新。";
    case 85:return L"临时目录不支持文件权限保护。请使用本机 NTFS 卷上的临时目录。";
    default:return L"运行环境自检失败，未启动安装。";
    }
}
#endif
