/* Sony's unchanged executable owns the installation UI, firmware transfer and
 * activation. The bridge reports errors without issuing do_fw_upgrade.
 * Compile with function/data section GC so the unused custom UI/activation
 * implementation included for shared receipt/identity primitives is absent. */
#define RX_SONY_BRIDGE 1
#define wWinMain rx_unused_gui_main
#define rx_entry rx_unused_gui_entry
#include "windows.c"
#undef wWinMain
#undef rx_entry
#include <aclapi.h>
#ifdef RX_PORTABLE
#include RX_PORTABLE_FILES
#endif
#ifndef RX_REQUEST_FILE
#define RX_REQUEST_FILE L"ZX300-Remix.request"
#endif

/* With no console, an early return used to look like a broken EXE. Report
 * errors only on interactive launches, after releasing the protected tree.
 * Use trusted text, never display raw helper output or a device identifier. */
#ifndef RX_ROUTER_FIXTURE
#ifndef RX_PORTABLE
static const wchar_t sony_usb_error[] =
    L"未找到唯一匹配的播放器。请只连接一台受支持的 WALKMAN，在播放器上开启 USB 大容量存储，"
    L"确认资源管理器中出现内部存储盘符。\n\n本次未启动 Sony 更新窗口。";
#endif
static void sony_warn(int code,const wchar_t *reason) {
    wchar_t message[768],path[MAX_PATH],number[11];
    const wchar_t *log=L"";
    rx_decimal_w(number,(unsigned)code);
    if(home[0]&&join(path,home,L"sony-bridge.log")&&regular(path))log=path;
    if(RX_W(message,768,reason,L"\n\n错误码 ",number,log[0]?L"\n日志  ":L"",log)<0)
        wcscpy(message,L"更新未通过核验。请保留事务记录和备份。");
    MessageBoxW(NULL,message,L"ZX300 Remix · 更新检查",MB_OK|MB_ICONWARNING|MB_SETFOREGROUND);
}
#endif

typedef struct {const wchar_t *name;const char *sha;} SonyFile;
static const SonyFile sony_files[]={RX_SONY_FILES};
typedef struct {wchar_t path[MAX_PATH];PSECURITY_DESCRIPTOR original;} SonyProtection;
static SonyProtection sony_protection[256];
static unsigned sony_protection_count;
static int sony_lock_path(const wchar_t *path,int directory_path) {
    BYTE everyone[SECURITY_MAX_SID_SIZE];DWORD bytes=sizeof(everyone),rc;
    EXPLICIT_ACCESSW entry;PACL old_acl=NULL,new_acl=NULL;PSECURITY_DESCRIPTOR original=NULL;unsigned i;
    for(i=0;i<sony_protection_count;i++)if(!wcscmp(path,sony_protection[i].path))return 1;
    if(sony_protection_count>=256)return 0;
    {DWORD attributes=GetFileAttributesW(path);
     if(attributes==INVALID_FILE_ATTRIBUTES||(attributes&FILE_ATTRIBUTE_REPARSE_POINT))return 0;}
    if(!CreateWellKnownSid(WinWorldSid,NULL,everyone,&bytes))return 0;
    rc=GetNamedSecurityInfoW((LPWSTR)path,SE_FILE_OBJECT,DACL_SECURITY_INFORMATION,NULL,NULL,&old_acl,NULL,&original);
    if(rc!=ERROR_SUCCESS||!old_acl){if(original)LocalFree(original);return 0;}
    ZeroMemory(&entry,sizeof(entry));
    entry.grfAccessPermissions=FILE_WRITE_DATA|FILE_APPEND_DATA|FILE_WRITE_EA|FILE_WRITE_ATTRIBUTES|DELETE;
    if(directory_path)entry.grfAccessPermissions|=FILE_DELETE_CHILD;
    entry.grfAccessMode=DENY_ACCESS;entry.grfInheritance=NO_INHERITANCE;
    entry.Trustee.TrusteeForm=TRUSTEE_IS_SID;entry.Trustee.TrusteeType=TRUSTEE_IS_WELL_KNOWN_GROUP;
    entry.Trustee.ptstrName=(LPWSTR)everyone;
    rc=SetEntriesInAclW(1,&entry,old_acl,&new_acl);
    if(rc==ERROR_SUCCESS)rc=SetNamedSecurityInfoW((LPWSTR)path,SE_FILE_OBJECT,DACL_SECURITY_INFORMATION,NULL,NULL,new_acl,NULL);
    if(new_acl)LocalFree(new_acl);
    if(rc!=ERROR_SUCCESS){LocalFree(original);return 0;}
    wcscpy(sony_protection[sony_protection_count].path,path);
    sony_protection[sony_protection_count++].original=original;
    return 1;
}
static int sony_release(void) {
    int ok=1;BOOL present,defaulted;PACL acl;
    while(sony_protection_count){SonyProtection *p=&sony_protection[--sony_protection_count];
        if(!GetSecurityDescriptorDacl(p->original,&present,&acl,&defaulted)||!present||
           SetNamedSecurityInfoW(p->path,SE_FILE_OBJECT,DACL_SECURITY_INFORMATION,NULL,NULL,acl,NULL)!=ERROR_SUCCESS)ok=0;
        LocalFree(p->original);
    }
    return ok;
}

/* A recorded launch is ambiguous even if the child fails or the user cancels.
 * Never restart Sony's activation path automatically after any launch intent. */
#if !defined(RX_UNIFIED) && !defined(RX_PORTABLE)
static int sony_action(int intent_exists,int intent_valid,int device_valid,int roots_clean) {
    if(intent_exists)return intent_valid?2:0;
    return device_valid&&roots_clean?1:0;
}
#endif
static void sony_wait_for_exit(HANDLE child) {
    /* A timeout is not permission to release SFX files under an active UI. */
    while(WaitForSingleObject(child,1000)!=WAIT_OBJECT_0)Sleep(100);
}
static int sony_protect(const wchar_t *base) {
    size_t i,j,base_length=wcslen(base);wchar_t path[MAX_PATH];char actual[65];
    /* Sony uses exclusive CFile readers. Protect the private launch tree with
     * temporary deny-write/delete ACLs instead of conflicting read handles.
     * Keep READ_CONTROL/WRITE_DAC unchanged so original ACLs can be restored. */
    if(!sony_lock_path(base,1))return 0;
    for(i=0;i<sizeof(sony_files)/sizeof(sony_files[0]);i++) {
        if(!join(path,base,sony_files[i].name)||!regular(path))return 0;
        for(j=base_length+1;path[j];j++)if(path[j]==L'\\'){
            path[j]=0;if(!sony_lock_path(path,1))return 0;path[j]=L'\\';
        }
        if(!sony_lock_path(path,0)||!hash_file(path,actual)||strcmp(actual,sony_files[i].sha))return 0;
    }
    return 1;
}
#ifdef RX_PORTABLE
#include "portable.h"
#elif defined(RX_UNIFIED)
#include "unified_host.h"
#else
static const wchar_t *sony_reason=L"安装器自检失败，请确认文件完整。";
static int sony_plain_directory(const wchar_t *path) {
    DWORD a=GetFileAttributesW(path);
    return a!=INVALID_FILE_ATTRIBUTES&&(a&FILE_ATTRIBUTE_DIRECTORY)&&!(a&FILE_ATTRIBUTE_REPARSE_POINT);
}
#ifdef RX_PREVIOUS
static int sony_previous_ready(const wchar_t *root) {
    wchar_t previous[MAX_PATH],proof[MAX_PATH];
    return join(previous,root,RX_PREVIOUS)&&sony_plain_directory(previous)&&
           join(proof,previous,L"request.txt")&&matches(proof,RX_PREV_REQUEST)&&
           join(proof,previous,L"result.txt")&&matches(proof,RX_PREV_RESULT)&&
           join(proof,previous,L"host-confirmed.txt")&&matches(proof,RX_PREV_RESULT)&&
           join(proof,previous,L"state")&&matches(proof,RX_PREV_STATE)&&
           join(proof,previous,L"system-backup-policy")&&matches(proof,RX_PREV_POLICY)&&
           join(proof,previous,L"backup")&&sony_plain_directory(proof);
}
/* This current-package directory is outside the immutable RX/history trees.
 * Only two exact, hash-bound names are allowed; never overwrite or unlink.
 * The second slot retains a duplicate root UPG if an identical first archive
 * already exists. Both slots occupied plus another root copy is ambiguous. */
static int sony_archive_inventory(const wchar_t *base,int *present) {
    wchar_t pattern[MAX_PATH],path[MAX_PATH];WIN32_FIND_DATAW item;HANDLE search;DWORD error;int ok=1,bit;
    *present=0;
    if(!sony_plain_directory(base)||!join(pattern,base,L"*"))return 0;
    search=FindFirstFileW(pattern,&item);
    if(search==INVALID_HANDLE_VALUE)return GetLastError()==ERROR_FILE_NOT_FOUND;
    do {
        if(!wcscmp(item.cFileName,L".")||!wcscmp(item.cFileName,L".."))continue;
        bit=!wcscmp(item.cFileName,L"superseded.bin")?1:!wcscmp(item.cFileName,L"superseded-root.bin")?2:0;
        if(!bit||(*present&bit)||!join(path,base,item.cFileName)||!matches(path,RX_SUPERSEDED_SHA)){ok=0;break;}
        *present|=bit;
    } while(FindNextFileW(search,&item));
    error=GetLastError();FindClose(search);
    return ok&&error==ERROR_NO_MORE_FILES&&(*present!=2);
}
static int sony_archive_previous(const wchar_t *root,const wchar_t *upg) {
    wchar_t archive[MAX_PATH],target[MAX_PATH];int present,root_exists=!absent(upg);
    if(!hex_string(RX_SUPERSEDED_SHA,64)||!join(archive,root,RX_PREVIOUS_ARCHIVE)||
       (root_exists&&!matches(upg,RX_SUPERSEDED_SHA)))return 0;
    if(absent(archive)) {
        if(!root_exists||!CreateDirectoryW(archive,NULL))return 0;
    }
    if(!sony_archive_inventory(archive,&present))return 0;
    if(!root_exists)return (present&1)!=0;
    if(present==3||!join(target,archive,present?L"superseded-root.bin":L"superseded.bin")||
       !absent(target)||!matches(upg,RX_SUPERSEDED_SHA))return 0;
    /* A direct child of the same USB root, without reparse points: this is a
     * same-volume rename. MoveFileW cannot replace an existing destination. */
    if(!MoveFileW(upg,target)||!absent(upg)||!matches(target,RX_SUPERSEDED_SHA))return 0;
    return sony_archive_inventory(archive,&present)&&(present&1);
}
static int sony_retained_ready(const wchar_t *root) {
    wchar_t archive[MAX_PATH];int present;
    return join(archive,root,RX_PREVIOUS_ARCHIVE)&&
           sony_archive_inventory(archive,&present)&&(present&1);
}
#endif
static int sony_prepare_roots(const wchar_t *root,int (*persist)(void)) {
    wchar_t upg[MAX_PATH],part[MAX_PATH],request[MAX_PATH],tx[MAX_PATH],id[17];size_t i;
    if(!sony_plain_directory(root)||!hex_string(RX_PACKAGE_ID,16))return 0;
    for(i=0;i<16;i++)id[i]=(wchar_t)RX_PACKAGE_ID[i];id[16]=0;
    if(!join(upg,root,L"NW_WM_FW.UPG")||!join(part,root,L"NW_WM_FW.UPG.remix-part")||
       !join(request,root,RX_REQUEST_FILE)||RX_W(tx,MAX_PATH,root,L"\\RX",id)<0||
       !absent(part)||!absent(request)||!absent(tx))return 0;
#ifdef RX_PREVIOUS
    if(!sony_previous_ready(root)||!sony_archive_previous(root,upg)||!persist()||
       !sony_retained_ready(root)||!sony_previous_ready(root))return 0;
#else
    (void)persist; /* No release proof: preserve the original root-UPG refusal. */
#endif
    return absent(upg)&&absent(part)&&absent(request)&&absent(tx);
}
static int sony_bridge_main(void) {
    wchar_t base[MAX_PATH],exe[MAX_PATH],request[MAX_PATH],lock_path[MAX_PATH],command[MAX_PATH+3];
    char record[512],hash[65];DWORD n;size_t i;int length,result=40;
    STARTUPINFOW start;PROCESS_INFORMATION child;
    instance=GetModuleHandleW(NULL);skip_system=RX_SONY_SKIP;
    ZeroMemory(&child,sizeof(child));
    if(!RX_PACKAGE_READY)return 30;
    sony_reason=L"需要管理员权限才能运行安装器。";
    if(!IsUserAnAdmin())return 30;
    sony_reason=L"无法访问本机安装记录。请检查用户目录权限和路径长度。";
    if(!initialize_paths()){home[0]=0;return 30;}
    if(!join(journal,home,L"sony-launch-intent.txt"))return 31;
    status(L"原版 Sony 界面模式：本助手只检查设备、准备请求并核验回执，不发送更新命令。",0);
    n=GetModuleFileNameW(NULL,base,MAX_PATH);
    if(!n||n>=MAX_PATH)goto done;
    i=n;while(i&&base[i-1]!=L'\\')i--;if(!i)goto done;base[i-1]=0;
    /* Resolve the verified chain on the actual OS before touching USB,
     * setting ACLs, creating RX1 or recording a launch intent. */
    int host_error=rx_check_host(base);
    if(host_error){sony_reason=rx_host_message(host_error);result=host_error;goto done;}
    sony_reason=L"安装目录保护或原版组件校验失败。请检查临时目录权限和安装包完整性。";
    if(!sony_protect(base))goto done;
    sony_reason=L"USB 检测工具解包或校验失败，请检查安装包完整性。";
    if(!extract_tool())goto done;
    sony_reason=L"无法锁定安装记录。请检查是否已有更新程序正在运行。";
    if(!join(lock_path,home,L"host.lock")||(!absent(lock_path)&&!regular(lock_path)))goto done;
    host_lock=CreateFileW(lock_path,GENERIC_READ|GENERIC_WRITE,0,NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(host_lock==INVALID_HANDLE_VALUE)goto done;
    if(!absent(journal)) {
        sony_reason=L"原更新请求无法核验。请保留现有事务和备份，勿重复刷写。";
        int valid=read_small(journal,record,sizeof(record))&&parse_request(record,nonce,serial_hash,&skip_system);
        if(sony_action(1,valid,0,0)!=2)goto done;
#ifdef RX_RETRY_BEFORE_TRANSFER
        {
            wchar_t retry[MAX_PATH],root_request[MAX_PATH],root_upg[MAX_PATH],tx[MAX_PATH],result_path[MAX_PATH],command_retry[MAX_PATH+3];
            char on_device[512],journal_hash[65];wchar_t id[17];size_t j;
            for(j=0;j<16;j++)id[j]=(wchar_t)RX_PACKAGE_ID[j];id[16]=0;
            if(!find_device(drive,hash)||strcmp(hash,serial_hash)||!space_ready(drive))goto done;
            if(!join(retry,home,L"sony-retry-intent.txt")||!absent(retry)||
               !join(root_request,drive,L"ZX300-Remix.request")||
               !join(root_upg,drive,L"NW_WM_FW.UPG")||
               RX_W(tx,MAX_PATH,drive,L"RX",id)<0||
               !join(result_path,tx,L"result.txt")||
               !absent(root_upg)||!absent(tx)||!absent(result_path)||
               !read_small(root_request,on_device,sizeof(on_device))||strcmp(record,on_device)||
               !hash_file(journal,journal_hash)||strcmp(journal_hash,RX_RETRY_REQUEST_SHA)||
               !device_identity(drive,hash)||strcmp(hash,serial_hash))goto done;
            /* This second launch is explicitly linked to the unchanged RX1.
             * Persist a separate attempt before starting Sony; a crash cannot
             * produce an automatic third launch. */
            if(!new_file(retry,(const BYTE*)record,(DWORD)strlen(record))||!flush_drive())goto done;
            if(!join(exe,base,L"SoftwareUpdateTool.exe")||RX_W(command_retry,MAX_PATH+3,L"\"",exe,L"\"")<0)goto done;
            ZeroMemory(&start,sizeof(start));start.cb=sizeof(start);
            start.dwFlags=STARTF_USESHOWWINDOW;start.wShowWindow=SW_SHOWNORMAL;
            if(!CreateProcessW(exe,command_retry,NULL,NULL,FALSE,0,NULL,base,&start,&child))goto done;
            CloseHandle(child.hThread);child.hThread=NULL;
            status(L"已关联保留的传输前失败记录，使用同一请求重新打开 Sony 窗口。",0);
            state=RX_WAITING;result=wait_receipt()?0:42;goto done;
        }
#endif
        status(L"检测到原官方窗口启动意图记录。只继续核验，不再次启动更新界面。",0);
        state=RX_WAITING;result=wait_receipt()?0:42;goto done;
    }
    sony_reason=sony_usb_error;
    if(!find_device(drive,serial_hash))goto done;
    sony_reason=L"播放器存储空间检查未通过。请查看日志中的容量要求，保留旧事务和备份。";
    if(!space_ready(drive))goto done;
    /* Identity is checked both before preserving the predecessor and before
     * issuing RX1. Existing launch intents took the wait-only branch above. */
    sony_reason=L"播放器身份复核失败。请检查 USB 连接和安装包适用机型。";
    if(!device_identity(drive,hash)||strcmp(hash,serial_hash))goto done;
    sony_reason=L"旧更新文件、安装回执或目录与此包不匹配。请保留旧记录，核对播放器当前系统和安装包。";
    if(sony_action(0,0,1,sony_prepare_roots(drive,flush_drive))!=1)goto done;
    sony_reason=L"无法确认或保存本次更新请求。请保留播放器和电脑上的事务记录。";
    if(!join(request,drive,RX_REQUEST_FILE)||!device_identity(drive,hash)||strcmp(hash,serial_hash)||!random_nonce())goto done;
    length=RX_A(record,sizeof(record),"RX1\n",RX_PACKAGE_ID,"\n",nonce,"\n",skip_system?"explicit-skip":"full","\n",serial_hash,"\n",RX_PACKAGE_SHA,"\n");
    if(length<=0||!new_file(request,(const BYTE*)record,(DWORD)length)||!flush_drive())goto done;
    if(!new_file(journal,(const BYTE*)record,(DWORD)length))goto done;
    /* Persist before CreateProcess: a crash cannot produce a second activation. */
    sony_reason=L"已记录更新请求，但无法打开 Sony 更新窗口。请保留记录，勿重复刷写。";
    if(!join(exe,base,L"SoftwareUpdateTool.exe")||RX_W(command,MAX_PATH+3,L"\"",exe,L"\"")<0)goto done;
    ZeroMemory(&start,sizeof(start));start.cb=sizeof(start);
    start.dwFlags=STARTF_USESHOWWINDOW;start.wShowWindow=SW_SHOWNORMAL;
    if(!CreateProcessW(exe,command,NULL,NULL,FALSE,0,NULL,base,&start,&child))goto done;
    status(L"已启动原版 Sony 安装窗口。由该窗口决定是否更新；官方退出码不作为 Remix 成功依据。",0);
    CloseHandle(child.hThread);child.hThread=NULL;
    state=RX_WAITING;result=wait_receipt()?0:42;
done:
    if(result==42)sony_reason=state==RX_FAILED?
        L"播放器报告安装未完成。请检查日志中的回退状态，保留事务和备份。":
        L"尚未确认安装结果。请保持 USB 连接，保留事务和备份，勿重复刷写。";
    if(result)status(sony_reason,0);
    if(child.hProcess) {
        status(L"等待官方窗口退出；期间保留安装文件和事务锁，窗口退出不代表安装成功。",0);
        sony_wait_for_exit(child.hProcess);
        CloseHandle(child.hProcess);
    }
    if(child.hThread)CloseHandle(child.hThread);
    if(host_lock!=INVALID_HANDLE_VALUE)CloseHandle(host_lock);
    if(!sony_release()){sony_reason=L"安装目录权限恢复失败，请保留目录用于诊断。";status(sony_reason,0);result=43;}
    return result;
}
static int sony_self_test(void) {
    if(sony_action(0,0,1,1)!=1||sony_action(0,0,0,1)||sony_action(0,0,1,0))return 51;
    if(sony_action(1,1,0,0)!=2||sony_action(1,1,1,1)!=2||sony_action(1,0,1,1))return 52;
    return 0;
}
#ifdef RX_ENABLE_FIXTURE_TESTS
/* Isolated filesystem fixture only: never enumerate USB, open a volume,
 * create RX1/intent, launch Sony or invoke firmware transport. */
static int sony_fixture_persist(void) {return 1;}
static int sony_fixture_flush_failure(void) {return 0;}
static int sony_ui_fixture(void) {
    wchar_t base[MAX_PATH],exe[MAX_PATH],payload[MAX_PATH],command[MAX_PATH+3];
    DWORD n,code=0;size_t i;STARTUPINFOW start;PROCESS_INFORMATION child;
    n=GetModuleFileNameW(NULL,base,MAX_PATH);if(!n||n>=MAX_PATH)return 80;
    i=n;while(i&&base[i-1]!=L'\\')i--;if(!i)return 80;base[i-1]=0;
    if(!join(payload,base,L"Data\\Device\\NW_WM_FW.UPG")||!absent(payload))return 81;
    if(!sony_protect(base)){sony_release();return 82;}
    if(!join(exe,base,L"SoftwareUpdateTool.exe")||RX_W(command,MAX_PATH+3,L"\"",exe,L"\"")<0){sony_release();return 83;}
    ZeroMemory(&start,sizeof(start));ZeroMemory(&child,sizeof(child));start.cb=sizeof(start);
    start.dwFlags=STARTF_USESHOWWINDOW;start.wShowWindow=SW_SHOWNORMAL;
    if(!CreateProcessW(exe,command,NULL,NULL,FALSE,0,NULL,base,&start,&child)){sony_release();return 84;}
    CloseHandle(child.hThread);sony_wait_for_exit(child.hProcess);
    GetExitCodeProcess(child.hProcess,&code);CloseHandle(child.hProcess);
    return sony_release()?(int)code:85;
}
static int sony_sharing_test(void) {
    wchar_t base[MAX_PATH],path[MAX_PATH],renamed[MAX_PATH];DWORD n;size_t i;HANDLE reader,writer;
    n=GetModuleFileNameW(NULL,base,MAX_PATH);if(!n||n>=MAX_PATH)return 70;
    i=n;while(i&&base[i-1]!=L'\\')i--;if(!i)return 70;base[i-1]=0;
    if(!sony_protect(base)||!join(path,base,L"protected.bin")||!join(renamed,base,L"renamed.bin"))return 71;
    reader=CreateFileW(path,GENERIC_READ,0,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(reader==INVALID_HANDLE_VALUE)return 72;
    CloseHandle(reader);
    writer=CreateFileW(path,GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(writer!=INVALID_HANDLE_VALUE){CloseHandle(writer);return 73;}
    if(GetLastError()!=ERROR_ACCESS_DENIED||DeleteFileW(path))return 74;
    if(MoveFileW(path,renamed))return 76;
    writer=CreateFileW(renamed,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
    if(writer!=INVALID_HANDLE_VALUE){CloseHandle(writer);return 77;}
    if(!sony_release())return 75;
    writer=CreateFileW(path,GENERIC_WRITE,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(writer==INVALID_HANDLE_VALUE)return 75;
    /* A writer opened before protection must prevent admission too. */
    if(sony_protect(base)){CloseHandle(writer);sony_release();return 78;}
    CloseHandle(writer);if(!sony_release())return 79;
    return 0;
}
static int sony_lifetime_test(void) {
    wchar_t exe[MAX_PATH],command[MAX_PATH+32],guard[MAX_PATH];
    STARTUPINFOW start;PROCESS_INFORMATION child;DWORD begin,code;HANDLE held;size_t n;
    if(!GetModuleFileNameW(NULL,exe,MAX_PATH))return 61;
    wcscpy(guard,exe);n=wcslen(guard);while(n&&guard[n-1]!=L'\\')n--;if(!n)return 62;guard[n]=0;
    if(RX_W(command,MAX_PATH+32,L"\"",exe,L"\" --lifetime-child")<0)return 63;
    if(n+sizeof(L"lifetime-protected.tmp")/sizeof(wchar_t)>MAX_PATH)return 63;
    wcscpy(guard+n,L"lifetime-protected.tmp");
    held=CreateFileW(guard,GENERIC_READ|GENERIC_WRITE,FILE_SHARE_READ,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
    if(held==INVALID_HANDLE_VALUE)return 64;
    ZeroMemory(&start,sizeof(start));ZeroMemory(&child,sizeof(child));start.cb=sizeof(start);
    if(!CreateProcessW(exe,command,NULL,NULL,FALSE,CREATE_NO_WINDOW,NULL,NULL,&start,&child)){CloseHandle(held);return 65;}
    begin=GetTickCount();
    if(WaitForSingleObject(child.hProcess,0)!=WAIT_TIMEOUT||DeleteFileW(guard)){CloseHandle(held);return 66;}
    sony_wait_for_exit(child.hProcess);
    if(GetTickCount()-begin<250||!GetExitCodeProcess(child.hProcess,&code)||code!=0){CloseHandle(held);return 67;}
    if(DeleteFileW(guard)){CloseHandle(held);return 68;}
    CloseHandle(held);CloseHandle(child.hThread);CloseHandle(child.hProcess);
    return DeleteFileW(guard)?0:69;
}
#endif
void __cdecl rx_entry(void) {
    int count=0,result=2;LPWSTR *argv=CommandLineToArgvW(GetCommandLineW(),&count);
    if(argv&&count==2&&!wcscmp(argv[1],L"--self-test"))result=self_test();
    else if(argv&&count==2&&!wcscmp(argv[1],L"--host-check"))result=rx_check_host(NULL);
#ifdef RX_ENABLE_FIXTURE_TESTS
    else if(argv&&count==2&&!wcscmp(argv[1],L"--ack-self-test"))result=ack_self_test();
    else if(argv&&count==2&&!wcscmp(argv[1],L"--bridge-self-test"))result=sony_self_test();
    else if(argv&&count==2&&!wcscmp(argv[1],L"--lifetime-self-test"))result=sony_lifetime_test();
    else if(argv&&count==2&&!wcscmp(argv[1],L"--sharing-self-test"))result=sony_sharing_test();
    else if(argv&&count==3&&!wcscmp(argv[1],L"--handoff-fixture"))result=sony_prepare_roots(argv[2],sony_fixture_persist)?0:90;
    else if(argv&&count==3&&!wcscmp(argv[1],L"--handoff-flush-failure"))result=sony_prepare_roots(argv[2],sony_fixture_flush_failure)?0:90;
    else if(argv&&count==2&&!wcscmp(argv[1],L"--ui-fixture"))result=sony_ui_fixture();
    else if(argv&&count==2&&!wcscmp(argv[1],L"--lifetime-child")){Sleep(350);result=0;}
#endif
    else if(argv&&count==1){
        if(sony_self_test()==0)result=sony_bridge_main();
        if(result)sony_warn(result,sony_reason);
    }
    if(argv)LocalFree(argv);ExitProcess((UINT)result);
}
#endif /* RX_PORTABLE / RX_UNIFIED */
