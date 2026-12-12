/* An unprivileged compatibility diagnostic, not linked to the updater. */
#include <windows.h>
#include <shellapi.h>
#include "host_compat.h"
static int equal(const wchar_t *a,const wchar_t *b){
    while(*a&&*a==*b){a++;b++;}
    return *a==*b;
}
void __cdecl rx_entry(void){
    int count=0,rc=2;
    LPWSTR *argv=CommandLineToArgvW(GetCommandLineW(),&count);
    if(argv&&count==2&&equal(argv[1],L"--self-test"))rc=rx_matrix_test();
    else if(argv&&(count==1||(count==2&&equal(argv[1],L"--host-check")))){
        wchar_t temp[MAX_PATH];DWORD n=GetTempPathW(MAX_PATH,temp);
        rc=n&&n<MAX_PATH?rx_check_host(temp):85;
        if(count==1)MessageBoxW(NULL,rx_host_message(rc),L"ZX300 Remix · Windows 环境自检",
                               MB_OK|(rc?MB_ICONWARNING:MB_ICONINFORMATION));
    }
    if(argv)LocalFree(argv);
    ExitProcess((UINT)rc);
}
