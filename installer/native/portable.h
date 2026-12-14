/* Native entry for the portable Sony SFX. No device discovery or transport
 * here. Keep the verified tree protected until the local coordinator exits. */
static int portable_tree(const wchar_t *base,const wchar_t *self) {
    wchar_t pattern[MAX_PATH],path[MAX_PATH];
    WIN32_FIND_DATAW item;
    for(unsigned i=0;i<sony_protection_count;i++){
        const wchar_t *dir=sony_protection[i].path;
        DWORD attr=GetFileAttributesW(dir);
        if(attr==INVALID_FILE_ATTRIBUTES||(attr&FILE_ATTRIBUTE_REPARSE_POINT))return 0;
        if(!(attr&FILE_ATTRIBUTE_DIRECTORY))continue;
        if(!join(pattern,dir,L"*"))return 0;
        HANDLE search=FindFirstFileW(pattern,&item);
        if(search==INVALID_HANDLE_VALUE)return 0;
        int ok=1;
        do {
            unsigned j;
            if(!wcscmp(item.cFileName,L".")||!wcscmp(item.cFileName,L".."))continue;
            if(item.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT||!join(path,dir,item.cFileName)){
                ok=0;break;
            }
            if(!wcscmp(dir,base)&&!wcscmp(path,self)&&regular(path))continue;
            for(j=0;j<sony_protection_count;j++)if(!wcscmp(path,sony_protection[j].path))break;
            if(j==sony_protection_count){ok=0;break;}
        }while(FindNextFileW(search,&item));
        DWORD error=GetLastError();FindClose(search);
        if(!ok||error!=ERROR_NO_MORE_FILES)return 0;
    }
    return 1;
}

static int portable_run(int check_only,const wchar_t **reason) {
    wchar_t base[MAX_PATH],self[MAX_PATH],python[MAX_PATH],script[MAX_PATH],command[2*MAX_PATH+64];
    DWORD n,code=99;
    STARTUPINFOW start={0};PROCESS_INFORMATION child={0};
    *reason=L"安装程序路径过长或无效。请检查 Windows 临时目录。";
    n=GetModuleFileNameW(NULL,self,MAX_PATH);
    if(!n||n>=MAX_PATH||!regular(self))return 31;
    wcscpy(base,self);
    while(n&&base[n-1]!=L'\\')n--;
    if(!n)return 31;
    base[n-1]=0;
    int host_error=rx_check_host(base);
    if(host_error){*reason=rx_host_message(host_error);return host_error;}
    if(!check_only&&!IsUserAnAdmin()){
        *reason=L"安装需要管理员权限。请确认 Windows 提示，尚未启动更新。";
        return 30;
    }
    if(!sony_protect(base)||!portable_tree(base,self)){
        *reason=L"安装包校验失败或无法保护解压目录。请核对安装包和本机临时目录，尚未启动更新。";
        return 34;
    }
    if(check_only)return 0;
    if(!join(python,base,L"runtime\\python\\python.exe")||
       !join(script,base,L"installer\\portable_host.py")||
       RX_W(command,2*MAX_PATH+64,L"\"",python,L"\" -I -B \"",script,L"\" --interactive")<0)return 31;
    start.cb=sizeof(start);
    if(!CreateProcessW(python,command,NULL,NULL,FALSE,CREATE_NO_WINDOW,NULL,base,&start,&child)){
        *reason=L"无法启动内置 Python。请检查系统版本、架构和运行库，尚未启动更新。";
        return 45;
    }
    CloseHandle(child.hThread);
    sony_wait_for_exit(child.hProcess);
    if(!GetExitCodeProcess(child.hProcess,&code))code=99;
    CloseHandle(child.hProcess);
    *reason=L"本地安装助手未能完成核验。请保留所有记录和备份，不要重复刷写。";
    return (int)code;
}

void __cdecl rx_entry(void) {
    int count=0,result=1;LPWSTR *argv=CommandLineToArgvW(GetCommandLineW(),&count);
    if(argv&&count==2&&!wcscmp(argv[1],L"--self-test"))result=self_test();
    else if(argv&&count==2&&!wcscmp(argv[1],L"--host-check"))result=rx_check_host(NULL);
    else if(argv&&(count==1||(count==2&&!wcscmp(argv[1],L"--check-package")))){
        const wchar_t *reason=NULL;
        result=portable_run(count==2,&reason);
        if(!sony_release()){
            reason=L"安装目录权限恢复失败。请保留安装记录和临时目录。";
            result=46;
        }
        /* The coordinator reserves 2 for a warning it has already displayed. */
        if(count==1&&result&&result!=2)sony_warn(result,reason);
    }
    if(argv)LocalFree(argv);
    ExitProcess((UINT)result);
}
