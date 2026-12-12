/* One entry in the Sony SFX. A route is an exact, build-bound observation.
 * No firmware is selected by an editable version string on removable media. */
typedef struct {const wchar_t *folder;const char *request,*receipt;} rx_prior;
typedef struct {
    int stock;
    const wchar_t *id,*witness;
    const char *witness_hash;
    const rx_prior *history;
    unsigned count;
} rx_route;
#include RX_ROUTE_TABLE

static int rx_folder(const wchar_t *path){
    DWORD a=GetFileAttributesW(path);
    return a!=INVALID_FILE_ATTRIBUTES&&(a&FILE_ATTRIBUTE_DIRECTORY)&&!(a&FILE_ATTRIBUTE_REPARSE_POINT);
}
static int rx_snapshot(const wchar_t *root,const rx_route *rule){
    wchar_t path[MAX_PATH],file[MAX_PATH];WIN32_FIND_DATAW entry;
    unsigned count=0;HANDLE search;
    if(!join(path,root,L"RX*"))return 0;
    search=FindFirstFileW(path,&entry);
    if(search==INVALID_HANDLE_VALUE){
        if(GetLastError()!=ERROR_FILE_NOT_FOUND)return 0;
    }else{
        do{
            unsigned i;
            for(i=0;i<rule->count;i++)if(!wcscmp(entry.cFileName,rule->history[i].folder))break;
            if(i==rule->count||!join(path,root,entry.cFileName)||!rx_folder(path)||
               !join(file,path,L"request.txt")||!matches(file,rule->history[i].request)||
               !join(file,path,L"result.txt")||!matches(file,rule->history[i].receipt)||
               !join(file,path,L"host-confirmed.txt")||!matches(file,rule->history[i].receipt)||
               !join(file,path,L"state")||!matches(file,RX_COMMITTED_HASH)){
                FindClose(search);return 0;
            }
            count++;
        }while(FindNextFileW(search,&entry));
        DWORD error=GetLastError();FindClose(search);
        if(error!=ERROR_NO_MORE_FILES)return 0;
    }
    if(count!=rule->count)return 0;
    /* Every retained request, including the original unversioned one, must
       belong to an acknowledged transaction. Never remove it for admission. */
    if(!join(path,root,L"ZX300-Remix.request*"))return 0;
    search=FindFirstFileW(path,&entry);
    if(search==INVALID_HANDLE_VALUE){
        if(GetLastError()!=ERROR_FILE_NOT_FOUND)return 0;
    }else{
        do{
            unsigned i;
            if(!join(path,root,entry.cFileName)){FindClose(search);return 0;}
            for(i=0;i<rule->count;i++){
                wchar_t key[64];
                if(RX_W(key,64,L"ZX300-Remix.request.",rule->history[i].folder+2)<0)continue;
                if((!wcscmp(entry.cFileName,key)||!wcscmp(entry.cFileName,L"ZX300-Remix.request"))&&
                   matches(path,rule->history[i].request))break;
            }
            if(i==rule->count){FindClose(search);return 0;}
        }while(FindNextFileW(search,&entry));
        DWORD error=GetLastError();FindClose(search);
        if(error!=ERROR_NO_MORE_FILES)return 0;
    }
    if(rule->stock){
        const wchar_t *markers[]={L".astrapod-zx300",L".wiliwili-zx300",L"ZX300-Remix-Backups",
            L"ZX300-Remix-Bootstrap-Backup",L"NW_WM_FW.UPG",L"NW_WM_FW.UPG.remix-part"};
        for(unsigned i=0;i<sizeof(markers)/sizeof(*markers);i++)
            if(!join(path,root,markers[i])||!absent(path))return 0;
        if(!join(path,root,L"ZX300-FIRST-*"))return 0;
        search=FindFirstFileW(path,&entry);
        if(search!=INVALID_HANDLE_VALUE){FindClose(search);return 0;}
        return GetLastError()==ERROR_FILE_NOT_FOUND;
    }
    if(*rule->witness){
        if(!join(path,root,rule->witness)||!rx_folder(path)||
           !join(file,path,L"bootstrap.UPG")||!matches(file,rule->witness_hash)||
           !join(file,path,L"stage2-committed")||!regular(file))return 0;
    }
    return rule->count||*rule->witness;
}

static int rx_select(const wchar_t *root){
    int selected=-1;
    for(unsigned i=0;i<RX_COUNT;i++){
        if(!rx_snapshot(root,&rx_routes[i]))continue;
        if(selected>=0)return -1;
        selected=(int)i;
    }
    return selected;
}

#ifdef RX_ROUTER_FIXTURE
/* A fixture binary has no installation branch. */
void __cdecl rx_entry(void){
    int count=0,rc=99;LPWSTR *argv=CommandLineToArgvW(GetCommandLineW(),&count);
    if(argv&&count==2){int selected=rx_select(argv[1]);rc=selected<0?99:(10+selected);}
    if(argv)LocalFree(argv);ExitProcess((UINT)rc);
}
#else
static int rx_run(void){
    wchar_t base[MAX_PATH],file[MAX_PATH],sub[MAX_PATH],work[MAX_PATH],command[1024],locks[MAX_PATH];
    DWORD n=GetModuleFileNameW(NULL,base,MAX_PATH),code=99;
    int chosen=-1,resume=0,err;STARTUPINFOW start;PROCESS_INFORMATION child;
    instance=GetModuleHandleW(NULL);
    if(!n||n>=MAX_PATH||!IsUserAnAdmin()||!initialize_paths())return 30;
    while(n&&base[n-1]!=L'\\')n--;
    if(!n)return 31;
    base[n-1]=0;
    if((err=rx_check_host(base))!=0){status(rx_host_message(err),0);return err;}
    if(!join(locks,home,L"router.lock"))return 32;
    if(!absent(locks)&&!regular(locks))return 32;
    host_lock=CreateFileW(locks,GENERIC_READ|GENERIC_WRITE,0,NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(host_lock==INVALID_HANDLE_VALUE)return 33;
    if(!sony_protect(base)||!extract_tool())return 34;
    /* The original local journal takes priority over every fresh route.
       Children validate the full journal and never re-issue an intent. */
    for(unsigned i=0;i<RX_COUNT;i++){
        const rx_route *r=rx_routes+i;
        wchar_t local[MAX_PATH];
        if(!join(local,home,r->id))return 35;
        if(!r->stock){
            wchar_t parent[MAX_PATH];
            if(FAILED(SHGetFolderPathW(NULL,CSIDL_LOCAL_APPDATA,NULL,SHGFP_TYPE_CURRENT,parent))||
               !join(sub,parent,L"ZX300-Remix")||!join(local,sub,r->id))return 35;
        }
        if(!absent(local)&&!rx_folder(local))return 35;
        if(!join(file,local,r->stock?L"journal.json":L"sony-launch-intent.txt"))return 35;
        if(!absent(file)){
            if(!regular(file)||chosen>=0)return 36;
            chosen=(int)i;resume=1;
        }
    }
    if(!resume){
        if(!find_device(drive,serial_hash))return 37;
        chosen=rx_select(drive);
        if(chosen<0)return 38;
    }
    const rx_route *route=&rx_routes[chosen];
    if(!join(sub,base,route->id)||!rx_folder(sub))return 39;
    if(route->stock){
        OSVERSIONINFOW os={0};SYSTEM_INFO info;
        os.dwOSVersionInfoSize=sizeof(os);GetNativeSystemInfo(&info);
        if(!GetVersionExW(&os))return 41;
        const wchar_t *runtime=rx_use_compat_runtime(os.dwMajorVersion,info.wProcessorArchitecture)
            ?L"runtime\\compat\\python\\python.exe":L"runtime\\python\\python.exe";
        if(!join(work,home,route->id)||!join(file,sub,runtime))return 42;
        wchar_t args[768];char output[4096];
        if(RX_W(args,768,L"-I -B \"",sub,L"\\installer\\firmware\\stock_host.py\" --work \"",
                work,L"\" --sony-transfer --check-package")<0||!run_helper(file,sub,args,output,sizeof(output),180000)){
            status(L"内置首装运行库、ADB 或文件检查未通过，未发送更新。请检查 Windows 运行库和系统组件。",0);
            return 41;
        }
        if(RX_W(command,1024,L"\"",file,L"\" -I -B \"",sub,L"\\installer\\firmware\\stock_host.py\" --work \"",
                work,L"\" --sony-transfer",RX_STOCK_POLICY,resume?L"--resume":L"--apply")<0)return 42;
    }else{
        if(!join(file,sub,L"RemixBridge.exe")||RX_W(command,1024,L"\"",file,L"\"")<0)return 43;
    }
    if(!regular(file))return 44;
    ZeroMemory(&start,sizeof(start));start.cb=sizeof(start);ZeroMemory(&child,sizeof(child));
    if(!CreateProcessW(file,command,NULL,NULL,FALSE,CREATE_NO_WINDOW,NULL,sub,&start,&child))return 45;
    CloseHandle(child.hThread);sony_wait_for_exit(child.hProcess);
    if(!GetExitCodeProcess(child.hProcess,&code))code=99;
    CloseHandle(child.hProcess);return (int)code;
}
void __cdecl rx_entry(void){
    int count=0,result=2;LPWSTR *argv=CommandLineToArgvW(GetCommandLineW(),&count);
    if(argv&&count==2&&!wcscmp(argv[1],L"--self-test"))result=self_test();
    else if(argv&&count==2&&!wcscmp(argv[1],L"--host-check"))result=rx_check_host(NULL);
    else if(argv&&count==1){
        result=rx_run();
        if(result)status(L"统一安装未通过验收。请保留所有安装事务和备份，不要重复刷写。",0);
        if(!sony_release())result=46;
        if(host_lock!=INVALID_HANDLE_VALUE)CloseHandle(host_lock);
    }
    if(argv)LocalFree(argv);ExitProcess((UINT)result);
}
#endif
