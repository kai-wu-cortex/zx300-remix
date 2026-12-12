/* Native Windows 7 SP1 GUI. No Python, .NET, network or ADB dependency.
 * Package constants are supplied by the checked build tool; the default build
 * is a UI validation binary and cannot stage or trigger firmware. */
#include <windows.h>
#include <commctrl.h>
#include <shellapi.h>
#include <shlobj.h>
#include <wincrypt.h>
#include "host_compat.h"
#include "runtime.h"
#include "state.h"

#ifdef RX_PACKAGE_HEADER
#include RX_PACKAGE_HEADER
#else
#define RX_PACKAGE_READY 0
#define RX_PACKAGE_ID "0000000000000000"
#define RX_PACKAGE_SHA "0000000000000000000000000000000000000000000000000000000000000000"
#define RX_MANIFEST_SHA RX_PACKAGE_SHA
#define RX_SUPERSEDED_SHA ""
#define RX_USB_SHA ""
#define RX_MODEL "0x23000004"
#define RX_NEED_SKIP 0ULL /* Preview has no installable package. */
#define RX_NEED_FULL 0ULL
#endif
#define RX_SCSI_SHA "71893c46299d0465cad41c8dcd4fcf630e003e578648b32512760ef4a43e284a"
#define WM_RX_STATUS (WM_APP+1)
#define WM_RX_READY (WM_APP+2)
#define WM_RX_STOPPED (WM_APP+3)
#define ID_CHECK 101
#define ID_INSTALL 102
#define ID_SKIP 103
#define ID_FOLDER 104

static HWND window, status_label, detail_label, progress, check_button, install_button, skip_box;
static HINSTANCE instance;
static HFONT font, title_font;
static rx_state state = RX_IDLE;
static volatile LONG busy;
static BOOL preview;
static BOOL skip_system;
static wchar_t home[MAX_PATH], tool[MAX_PATH], journal[MAX_PATH], drive[4];
static char serial_hash[65], nonce[65];
static HANDLE host_lock = INVALID_HANDLE_VALUE;

static int hex_string(const char *s, size_t size) {
    size_t i;
    if (strlen(s)!=size) return 0;
    for(i=0;i<size;i++) if(!((s[i]>='0'&&s[i]<='9')||(s[i]>='a'&&s[i]<='f'))) return 0;
    return 1;
}
static int regular(const wchar_t *path) {
    DWORD a=GetFileAttributesW(path);
    return a!=INVALID_FILE_ATTRIBUTES && !(a&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY));
}
static int absent(const wchar_t *path) {
    DWORD a=GetFileAttributesW(path), e=GetLastError();
    return a==INVALID_FILE_ATTRIBUTES && (e==ERROR_FILE_NOT_FOUND || e==ERROR_PATH_NOT_FOUND);
}
static int directory(const wchar_t *path) {
    DWORD a=GetFileAttributesW(path);
    if(a==INVALID_FILE_ATTRIBUTES) return CreateDirectoryW(path,NULL)!=0;
    return (a&FILE_ATTRIBUTE_DIRECTORY) && !(a&FILE_ATTRIBUTE_REPARSE_POINT);
}
static int join(wchar_t *out, const wchar_t *base, const wchar_t *name) {
    return RX_W(out,MAX_PATH,base,L"\\",name)>0;
}
static void status(const wchar_t *text, int value) {
#ifdef RX_SONY_BRIDGE
    wchar_t path[MAX_PATH];char utf8[2048];DWORD written;HANDLE f;int n;
    (void)value;
    if(!home[0]||!join(path,home,L"sony-bridge.log"))return;
    if(!absent(path)&&!regular(path))return;
    n=WideCharToMultiByte(CP_UTF8,0,text,-1,utf8,sizeof(utf8)-2,NULL,NULL);
    if(n<=0)return;utf8[n-1]='\r';utf8[n]='\n';
    f=CreateFileW(path,FILE_APPEND_DATA,FILE_SHARE_READ,NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(f!=INVALID_HANDLE_VALUE){WriteFile(f,utf8,(DWORD)n+1,&written,NULL);FlushFileBuffers(f);CloseHandle(f);}
#else
    wchar_t *copy=(wchar_t*)malloc((wcslen(text)+1)*sizeof(wchar_t));
    if(copy) { wcscpy(copy,text); if(!PostMessageW(window,WM_RX_STATUS,(WPARAM)value,(LPARAM)copy)) free(copy); }
#endif
}
static int space_ready(const wchar_t *root) {
    ULARGE_INTEGER available; DWORD sectors,bytes,free_clusters,clusters;
    ULONGLONG need=skip_system?RX_NEED_SKIP:RX_NEED_FULL;
    wchar_t needed[11],have[11],message[256];
    if(!GetDiskFreeSpaceW(root,&sectors,&bytes,&free_clusters,&clusters)||
       !sectors||!bytes||(ULONGLONG)sectors*bytes>65536||
       !GetDiskFreeSpaceExW(root,&available,NULL,NULL)) {
        status(L"无法确认存储空间或分配单元，已停止安装。",0);return 0;
    }
    if(available.QuadPart>=need) return 1;
    rx_decimal_w(needed,(unsigned)((need+1048575)>>20));
    rx_decimal_w(have,(unsigned)(available.QuadPart>>20));
    RX_W(message,256,L"本次安装需 ",needed,L" MiB，可用 ",have,L" MiB。空间含回退备份；请保留已有事务。仅写入有变化的文件。");
    status(message,0);return 0;
}
static int hash_handle(HANDLE input, const BYTE *memory, DWORD bytes, char out[65]) {
    HCRYPTPROV provider=0; HCRYPTHASH hash=0; BYTE buffer[65536], digest[32];
    DWORD got, length=32, offset=0; int ok=0;
    if(!CryptAcquireContextW(&provider,NULL,NULL,PROV_RSA_AES,CRYPT_VERIFYCONTEXT)) goto done;
    if(!CryptCreateHash(provider,CALG_SHA_256,0,0,&hash)) goto done;
    if(memory) {
        while(offset<bytes) { got=bytes-offset; if(got>65536) got=65536;
            if(!CryptHashData(hash,memory+offset,got,0)) goto done; offset+=got; }
    } else {
        for(;;) { if(!ReadFile(input,buffer,sizeof(buffer),&got,NULL)) goto done;
            if(!got) break; if(!CryptHashData(hash,buffer,got,0)) goto done; }
    }
    if(!CryptGetHashParam(hash,HP_HASHVAL,digest,&length,0)||length!=32) goto done;
    rx_hex(out,digest,32); ok=1;
done:
    if(hash) CryptDestroyHash(hash); if(provider) CryptReleaseContext(provider,0); return ok;
}
static int hash_file(const wchar_t *path, char out[65]) {
    HANDLE f; int result;
    if(!regular(path)) return 0;
    f=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_FLAG_SEQUENTIAL_SCAN,NULL);
    if(f==INVALID_HANDLE_VALUE) return 0;
    result=hash_handle(f,NULL,0,out); CloseHandle(f); return result;
}
static int matches(const wchar_t *path, const char *expected) {
    char actual[65]; return hash_file(path,actual)&&strcmp(actual,expected)==0;
}
static int new_file(const wchar_t *path, const BYTE *data, DWORD size) {
    HANDLE f; DWORD written; int ok;
    if(!absent(path)) return 0;
    f=CreateFileW(path,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
    if(f==INVALID_HANDLE_VALUE) return 0;
    ok=WriteFile(f,data,size,&written,NULL)&&written==size&&FlushFileBuffers(f);
    CloseHandle(f); return ok;
}
static int resource_data(int id, const BYTE **data, DWORD *size) {
    HRSRC r=FindResourceW(instance,MAKEINTRESOURCEW(id),RT_RCDATA); HGLOBAL h;
    if(!r) return 0; *size=SizeofResource(instance,r); h=LoadResource(instance,r);
    if(!h||!*size) return 0; *data=(const BYTE*)LockResource(h); return *data!=NULL;
}
static int extract_tool(void) {
    const BYTE *data; DWORD size; char actual[65];
    if(!resource_data(102,&data,&size)||!hash_handle(INVALID_HANDLE_VALUE,data,size,actual)||strcmp(actual,RX_SCSI_SHA)) return 0;
    if(!absent(tool)) return matches(tool,RX_SCSI_SHA);
    return new_file(tool,data,size)&&matches(tool,RX_SCSI_SHA);
}
/* A GUI parent has no reliable console handles. Supply three valid handles
 * and drain output while the child runs, including on old, small pipes. */
static int run_helper(const wchar_t *exe,const wchar_t *cwd,const wchar_t *arguments,
                      char *output,DWORD capacity,DWORD timeout) {
    SECURITY_ATTRIBUTES sa={sizeof(sa),NULL,TRUE};
    HANDLE reader=NULL,writer=NULL,input=INVALID_HANDLE_VALUE;
    STARTUPINFOW start;PROCESS_INFORMATION proc;wchar_t command[1024];
    DWORD code=1,total=0,begin;int ok=0,exited=0;
    if(!capacity)return 0;
    output[0]=0;
    if(!CreatePipe(&reader,&writer,&sa,4096))return 0;
    if(!SetHandleInformation(reader,HANDLE_FLAG_INHERIT,0))goto done;
    input=CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,0,NULL);
    if(input==INVALID_HANDLE_VALUE)goto done;
    ZeroMemory(&start,sizeof(start));ZeroMemory(&proc,sizeof(proc));start.cb=sizeof(start);
    start.dwFlags=STARTF_USESTDHANDLES|STARTF_USESHOWWINDOW;start.wShowWindow=SW_HIDE;
    start.hStdOutput=writer;start.hStdError=writer;start.hStdInput=input;
    if(RX_W(command,1024,L"\"",exe,L"\" ",arguments)<0)goto done;
    if(!CreateProcessW(exe,command,NULL,NULL,TRUE,CREATE_NO_WINDOW,NULL,cwd,&start,&proc))goto done;
    CloseHandle(writer);writer=NULL;begin=GetTickCount();
    for(;;){
        DWORD pending=0,got=0;
        if(GetTickCount()-begin>=timeout)break;
        if(!PeekNamedPipe(reader,NULL,0,NULL,&pending,NULL)&&GetLastError()!=ERROR_BROKEN_PIPE)break;
        if(pending){
            if(pending>=capacity-total||!ReadFile(reader,output+total,pending,&got,NULL)||!got)break;
            total+=got;continue;
        }
        if(exited){
            ok=GetExitCodeProcess(proc.hProcess,&code)&&!code&&!memchr(output,0,total);
            break;
        }
        DWORD wait=WaitForSingleObject(proc.hProcess,20);
        if(wait==WAIT_OBJECT_0)exited=1;
        else if(wait!=WAIT_TIMEOUT)break;
    }
    if(!exited&&WaitForSingleObject(proc.hProcess,0)==WAIT_TIMEOUT){
        TerminateProcess(proc.hProcess,2);WaitForSingleObject(proc.hProcess,5000);
    }
    CloseHandle(proc.hThread);CloseHandle(proc.hProcess);
    output[ok?total:0]=0;
done:
    if(input!=INVALID_HANDLE_VALUE)CloseHandle(input);
    if(writer)CloseHandle(writer);
    if(reader)CloseHandle(reader);
    return ok;
}
static int scsi(const wchar_t *arguments,char *output,DWORD capacity) {
    return matches(tool,RX_SCSI_SHA)&&run_helper(tool,home,arguments,output,capacity,20000);
}
#ifdef RX_ENABLE_FIXTURE_TESTS
static int helper_child(void){
    char block[1024];DWORD n;HANDLE input=GetStdHandle(STD_INPUT_HANDLE);
    if(!input||input==INVALID_HANDLE_VALUE||!ReadFile(input,block,1,&n,NULL)||n)return 1;
    memset(block,'R',sizeof(block));
    for(int i=0;i<12;i++)
        if(!WriteFile(GetStdHandle(STD_OUTPUT_HANDLE),block,sizeof(block),&n,NULL)||n!=sizeof(block))return 2;
    return 0;
}
static int helper_test(void){
    wchar_t exe[MAX_PATH];char out[16384];
    DWORD n=GetModuleFileNameW(NULL,exe,MAX_PATH);
    if(!n||n>=MAX_PATH)return 91;
    if(!run_helper(exe,NULL,L"--pipe-child",out,sizeof(out),5000)||strlen(out)!=12288)return 92;
    if(run_helper(exe,NULL,L"--pipe-child",out,24,5000)||out[0])return 93;
    if(run_helper(exe,NULL,L"--pipe-sleep",out,sizeof(out),150)||out[0])return 94;
    return 0;
}
#endif
static int field(const char *output,const char *prefix,char *value,size_t capacity) {
    const char *p=output; size_t n=strlen(prefix), length; int found=0;
    while(*p) { const char *end=strchr(p,'\n'); if(!end) end=p+strlen(p);
        if((size_t)(end-p)>=n&&!strncmp(p,prefix,n)) {
            const char *begin=p+n; while(begin<end&&(*begin==' '||*begin=='\t')) begin++;
            while(end>begin&&(end[-1]=='\r'||end[-1]==' ')) end--;
            length=(size_t)(end-begin); if(found||!length||length>=capacity) return 0;
            memcpy(value,begin,length); value[length]=0; found=1;
        }
        p=strchr(p,'\n'); if(!p) break; p++;
    }
    return found;
}
static int device_identity(const wchar_t *root,char hash[65]) {
    wchar_t args[256],letter[2]={root[0],0}; char output[16384],model[64],serial[65]; size_t i;
    if(root[0]<L'A'||root[0]>L'Z'||wcscmp(root+1,L":\\")) return 0;
    if(RX_W(args,256,L"-c ",letter,L": get_dnk_prop model_id")<0)return 0;
    if(!scsi(args,output,sizeof(output))||!field(output,"Model ID:",model,sizeof(model))||strcmp(model,RX_MODEL)) return 0;
    if(RX_W(args,256,L"-c ",letter,L": get_dnk_prop serial_num")<0)return 0;
    if(!scsi(args,output,sizeof(output))||!field(output,"Serial number:",serial,sizeof(serial))) return 0;
    for(i=0;serial[i];i++) if(!((serial[i]>='0'&&serial[i]<='9')||(serial[i]>='A'&&serial[i]<='Z')||(serial[i]>='a'&&serial[i]<='z')||serial[i]=='_'||serial[i]=='-')) return 0;
    if(!hash_handle(INVALID_HANDLE_VALUE,(const BYTE*)serial,(DWORD)strlen(serial),hash)) return 0;
    return !RX_USB_SHA[0]||!strcmp(hash,RX_USB_SHA);
}
static int find_device(wchar_t found[4], char hash[65]) {
    DWORD drives=GetLogicalDrives(); int i,count=0; wchar_t candidate[4]=L"A:\\",music[MAX_PATH]; char current[65];
    for(i=2;i<26;i++) if(drives&(1UL<<i)) {
        candidate[0]=(wchar_t)(L'A'+i); join(music,candidate,L"MUSIC");
        if(GetFileAttributesW(music)==INVALID_FILE_ATTRIBUTES) continue;
        if(device_identity(candidate,current)) { count++; wcscpy(found,candidate); strcpy(hash,current); }
    }
    return count==1;
}
static int initialize_paths(void) {
    wchar_t base[MAX_PATH], id[64]; size_t i;
    if(FAILED(SHGetFolderPathW(NULL,CSIDL_LOCAL_APPDATA,NULL,SHGFP_TYPE_CURRENT,base))) return 0;
    if(!join(home,base,L"ZX300-Remix")||!directory(home)) return 0;
    for(i=0;i<strlen(RX_PACKAGE_ID);i++) id[i]=(wchar_t)RX_PACKAGE_ID[i]; id[i]=0;
    wcscpy(base,home); if(!join(home,base,id)||!directory(home)) return 0;
    return join(tool,home,L"scsitool.exe")&&join(journal,home,L"activation-requested.txt");
}
static int read_small(const wchar_t *path,char *data,DWORD capacity) {
    HANDLE f; LARGE_INTEGER size; DWORD got; int ok=0;
    if(!regular(path)) return 0;
    f=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(f==INVALID_HANDLE_VALUE) return 0;
    if(GetFileSizeEx(f,&size)&&size.QuadPart>0&&size.QuadPart<(LONGLONG)capacity&&ReadFile(f,data,(DWORD)size.QuadPart,&got,NULL)&&got==(DWORD)size.QuadPart&&!memchr(data,0,got)) {data[got]=0;ok=1;}
    CloseHandle(f); return ok;
}
static int receipt_kind(const char *text,const char *challenge) {
    static const char *outcomes[]={"verified","rolled-back","stopped-before-write"};
    char expected[256];size_t i;
    if(!hex_string(challenge,64)) return 0;
    for(i=0;i<sizeof(outcomes)/sizeof(outcomes[0]);i++) {
        if(RX_A(expected,sizeof(expected),"RXR1\n",RX_PACKAGE_ID,"\n",challenge,"\n",outcomes[i],"\n",RX_MANIFEST_SHA,"\n")<0)return 0;
        if(!strcmp(text,expected)) return (int)i+1;
    }
    return 0;
}
static int preserve_small(const wchar_t *path) {
    wchar_t saved[MAX_PATH],number[11];unsigned n;
    if(absent(path))return 1;
    if(!regular(path))return 0;
    for(n=0;n<10000;n++) {
        rx_decimal_w(number,n);
        if(RX_W(saved,MAX_PATH,path,L".interrupted.",number)<0)return 0;
        if(absent(saved))return MoveFileW(path,saved)!=0;
    }
    return 0;
}
static int publish_ack(const wchar_t *path,const char *receipt) {
    wchar_t part[MAX_PATH];char saved[512];
    if(read_small(path,saved,sizeof(saved))&&!strcmp(saved,receipt))return 1;
    if(!preserve_small(path)||RX_W(part,MAX_PATH,path,L".part")<0||!preserve_small(part))return 0;
    if(!new_file(part,(const BYTE*)receipt,(DWORD)strlen(receipt)))return 0;
    if(!read_small(part,saved,sizeof(saved))||strcmp(saved,receipt))return 0;
    return MoveFileW(part,path)!=0;
}
static int parse_request(const char *text,char challenge[65],char usb[65],BOOL *skip) {
    char copy[512],*lines[6],*p;size_t i;
    if(strlen(text)>=sizeof(copy)||strchr(text,'\r')) return 0;
    strcpy(copy,text);p=copy;
    for(i=0;i<6;i++) {char *end=strchr(p,'\n');if(!end) return 0;*end=0;lines[i]=p;p=end+1;}
    if(*p||strcmp(lines[0],"RX1")||strcmp(lines[1],RX_PACKAGE_ID)||strcmp(lines[5],RX_PACKAGE_SHA)) return 0;
    if(!hex_string(lines[2],64)||!hex_string(lines[4],64)) return 0;
    if(strcmp(lines[3],"full")&&strcmp(lines[3],"explicit-skip")) return 0;
    strcpy(challenge,lines[2]);strcpy(usb,lines[4]);*skip=!strcmp(lines[3],"explicit-skip");return 1;
}
static int copy_resource(const wchar_t *path,int id,const char *hash) {
    const BYTE *data; DWORD size,written,offset=0,part; HANDLE file; char actual[65]; int ok=0;
    if(!absent(path)||!resource_data(id,&data,&size)||!hash_handle(INVALID_HANDLE_VALUE,data,size,actual)||strcmp(actual,hash)) return 0;
    file=CreateFileW(path,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_FLAG_SEQUENTIAL_SCAN,NULL);
    if(file==INVALID_HANDLE_VALUE) return 0;
    while(offset<size) { part=size-offset; if(part>65536) part=65536;
        if(!WriteFile(file,data+offset,part,&written,NULL)||written!=part) goto done;
        offset+=part; if(!(offset%(4*1024*1024))) status(L"正在传输固件，请保持 USB 连接…",10+(int)(70ULL*offset/size));
    }
    ok=FlushFileBuffers(file)!=0;
done:
    CloseHandle(file); return ok&&matches(path,hash);
}
static int flush_drive(void) {
    wchar_t name[8]=L"\\\\.\\A:"; HANDLE f; int ok;
    name[4]=drive[0]; f=CreateFileW(name,GENERIC_READ|GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,NULL,OPEN_EXISTING,0,NULL);
    if(f==INVALID_HANDLE_VALUE) return 0; ok=FlushFileBuffers(f)!=0; CloseHandle(f); return ok;
}
static int random_nonce(void) {
    HCRYPTPROV p=0; BYTE bytes[32]; int ok;
    if(!CryptAcquireContextW(&p,NULL,NULL,PROV_RSA_AES,CRYPT_VERIFYCONTEXT)) return 0;
    ok=CryptGenRandom(p,sizeof(bytes),bytes)!=0; CryptReleaseContext(p,0);
    if(ok) rx_hex(nonce,bytes,32);return ok;
}
static int wait_receipt(void) {
    DWORD start=GetTickCount(); wchar_t found[4],path[MAX_PATH],relative[80],ack[MAX_PATH],ack_relative[80]; char hash[65],data[512];
    wchar_t id[17];size_t i;for(i=0;i<16;i++)id[i]=(wchar_t)RX_PACKAGE_ID[i];id[16]=0;
    if(RX_W(relative,80,L"RX",id,L"\\result.txt")<0||RX_W(ack_relative,80,L"RX",id,L"\\host-confirmed.txt")<0)return 0;
    while(GetTickCount()-start<20UL*60*1000) {
        Sleep(2000);
        if(!find_device(found,hash)||strcmp(hash,serial_hash)) continue;
        join(path,found,relative);
        if(read_small(path,data,sizeof(data))) {
            int kind=receipt_kind(data,nonce);
            if(kind==1) {
                join(ack,found,ack_relative);wcscpy(drive,found);
                if(!publish_ack(ack,data)||!flush_drive()) {
                    status(L"设备已完成核验，但电脑确认记录未保存。请保持连接以继续核验。",95);return 0;
                }
                rx_step(&state,RX_VERIFIED_RECEIPT);status(L"安装完成：已读取并核验播放器回执。",100);return 1;
            }
            if(kind==2||kind==3) {
                rx_step(&state,RX_DEVICE_FAILED);
                status(kind==2?L"安装未完成：原文件已回退，请确认播放器正常启动。事务和备份已保留。":L"写入前已停止。原文件未替换，请保留事务记录和备份。",0);
                return 0;
            }
            /* A failure or unknown receipt remains evidence; never reinterpret it as success. */
            status(L"发现尚未通过核验的设备回执。请保留事务与备份。",90);
        }
    }
    rx_step(&state,RX_TIMEOUT); status(L"等待超时，结果尚未确认。重新打开可继续核验，不会再次触发更新。",90); return 0;
}
static DWORD WINAPI detect_worker(void *unused) {
    const BYTE *data; DWORD size; char hash[65],record[512]; wchar_t lock_path[MAX_PATH]; (void)unused;
    status(L"正在检查安装包…",2);
    if(preview||!RX_PACKAGE_READY) {status(L"界面验证版：尚未装入通过准入的固件，安装功能已禁用。",0);goto done;}
    int host_error=rx_check_host(NULL);
    if(host_error){status(rx_host_message(host_error),0);goto done;}
    if(!initialize_paths()||!extract_tool()||!resource_data(101,&data,&size)||!hash_handle(INVALID_HANDLE_VALUE,data,size,hash)||strcmp(hash,RX_PACKAGE_SHA)) {
        status(L"安装包校验失败。未访问或写入播放器。",0);goto done;
    }
    if(!absent(journal)) {
        if(!read_small(journal,record,sizeof(record))||!parse_request(record,nonce,serial_hash,&skip_system)) {
            status(L"本地事务记录无法核验。请保留文件，不能重新发起更新。",0);goto done;
        }
        join(lock_path,home,L"host.lock");
        if(!absent(lock_path)&&!regular(lock_path)) goto done;
        host_lock=CreateFileW(lock_path,GENERIC_READ|GENERIC_WRITE,0,NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
        if(host_lock==INVALID_HANDLE_VALUE) {status(L"另一个安装器仍在处理本次更新。",0);goto done;}
        state=RX_WAITING;status(L"正在继续核验原事务，不会再次发送更新请求。",85);wait_receipt();
        CloseHandle(host_lock);host_lock=INVALID_HANDLE_VALUE;goto done;
    }
    status(L"请连接一台 ZX300，并在播放器上开启 USB 存储。正在检测…",3);
    if(!find_device(drive,serial_hash)) {status(L"未找到唯一受支持的播放器。请检查 USB 存储、机型与连接。",0);goto done;}
    if(!space_ready(drive)) goto done;
    if(!absent(journal)) {status(L"检测到已请求的更新。请保留记录，使用本次事务继续核验。",0);goto done;}
    if(rx_step(&state,RX_PACKAGE_AND_DEVICE_OK)==RX_ENABLE_INSTALL) {status(L"播放器与安装包检测通过，可以开始安装。",5);PostMessageW(window,WM_RX_READY,0,0);}
done: InterlockedExchange(&busy,0);PostMessageW(window,WM_RX_STOPPED,0,0);return 0;
}
static DWORD WINAPI install_worker(void *unused) {
    wchar_t path[MAX_PATH],part[MAX_PATH],request[MAX_PATH],lock_path[MAX_PATH],args[256];
    char request_text[512],output[16384],hash[65]; int length; (void)unused;
    if(preview||!RX_PACKAGE_READY||!IsUserAnAdmin()) {status(L"安装需要管理员权限。请以管理员身份重新打开。尚未触发更新。",0);goto failed;}
    join(lock_path,home,L"host.lock");
    if(!absent(lock_path)&&!regular(lock_path)) goto failed;
    host_lock=CreateFileW(lock_path,GENERIC_READ|GENERIC_WRITE,0,NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(host_lock==INVALID_HANDLE_VALUE) {status(L"另一个安装器正在操作此事务。请等待它结束。",0);goto failed;}
    if(!absent(journal)||!device_identity(drive,hash)||strcmp(hash,serial_hash)) goto failed;
    if(!space_ready(drive)) goto failed;
    join(path,drive,L"NW_WM_FW.UPG"); join(part,drive,L"NW_WM_FW.UPG.remix-part"); join(request,drive,L"ZX300-Remix.request");
    if(!absent(path)||!absent(part)||!absent(request)) {status(L"播放器存在旧更新文件或请求。已停止；请保留并核对旧事务。",0);goto failed;}
    if(!random_nonce()||!copy_resource(part,101,RX_PACKAGE_SHA)) goto failed;
    if(!MoveFileW(part,path)) goto failed;
    length=RX_A(request_text,sizeof(request_text),"RX1\n",RX_PACKAGE_ID,"\n",nonce,"\n",skip_system?"explicit-skip":"full","\n",serial_hash,"\n",RX_PACKAGE_SHA,"\n");
    if(length<=0||length>=(int)sizeof(request_text)||!new_file(request,(const BYTE*)request_text,(DWORD)length)) goto failed;
    if(!device_identity(drive,hash)||strcmp(hash,serial_hash)||!matches(path,RX_PACKAGE_SHA)||!flush_drive()) goto failed;
    if(rx_step(&state,RX_STAGED_VERIFIED)!=RX_PERSIST_REQUEST) goto failed;
    if(!new_file(journal,(const BYTE*)request_text,(DWORD)length)) goto failed;
    if(rx_step(&state,RX_REQUEST_PERSISTED)!=RX_TRIGGER_ONCE) goto failed;
    status(L"已记录更新请求。播放器将进入固件更新，请勿拔线或关机。",85);
    {wchar_t letter[2]={drive[0],0};if(RX_W(args,256,L"-c ",letter,L": do_fw_upgrade")<0)goto failed;}
    (void)scsi(args,output,sizeof(output)); /* Ambiguous transport exit: wait; never retry. */
    rx_step(&state,RX_TRANSPORT_EXITED);wait_receipt();goto done;
failed:
    rx_step(&state,RX_DEVICE_FAILED);
    if(host_lock!=INVALID_HANDLE_VALUE) status(L"安装已停止。请保留暂存文件和事务记录；未自动重试更新。",0);
done:
    if(host_lock!=INVALID_HANDLE_VALUE) {CloseHandle(host_lock);host_lock=INVALID_HANDLE_VALUE;}
    InterlockedExchange(&busy,0);PostMessageW(window,WM_RX_STOPPED,0,0);return 0;
}
static int self_test(void) {
    char result[65],value[65],receipt[512],challenge[65],usb[65]; BOOL skip; rx_state s=RX_IDLE;
    char bounded[4];wchar_t wide[12];
    if(rx_matrix_test())return 15;
    if(RX_A(bounded,4,"a","bc")!=3||strcmp(bounded,"abc"))return 12;
    if(RX_A(bounded,3,"a","bc")!=-1||bounded[0])return 13;
    if(RX_W(wide,12,L"中文",L"\\",L"目录")!=5||wcscmp(wide,L"中文\\目录"))return 14;
    if(!hash_handle(INVALID_HANDLE_VALUE,(const BYTE*)"abc",3,result)||strcmp(result,"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")) return 2;
    if(!field("other\nModel ID: 0x23000004\r\n","Model ID:",value,sizeof(value))||strcmp(value,"0x23000004")) return 3;
    if(field("Model ID: a\nModel ID: b\n","Model ID:",value,sizeof(value))) return 4;
    memset(nonce,'a',64);nonce[64]=0;
    RX_A(receipt,sizeof(receipt),"RXR1\n",RX_PACKAGE_ID,"\n",nonce,"\nverified\n",RX_MANIFEST_SHA,"\n");
    if(receipt_kind(receipt,nonce)!=1||receipt_kind(receipt,"wrong")||receipt_kind("success",nonce)) return 5;
    RX_A(receipt,sizeof(receipt),"RXR1\n",RX_PACKAGE_ID,"\n",nonce,"\nrolled-back\n",RX_MANIFEST_SHA,"\n");
    if(receipt_kind(receipt,nonce)!=2) return 10;
    strcat(receipt,"extra\n");if(receipt_kind(receipt,nonce)) return 11;
    if(rx_step(&s,RX_CLICK_INSTALL)!=RX_REFUSE) return 6;
    RX_A(receipt,sizeof(receipt),"RX1\n",RX_PACKAGE_ID,"\n",nonce,"\nexplicit-skip\n",nonce,"\n",RX_PACKAGE_SHA,"\n");
    if(!parse_request(receipt,challenge,usb,&skip)||!skip||strcmp(challenge,nonce)||strcmp(usb,nonce)) return 7;
    strcat(receipt,"extra\n");if(parse_request(receipt,challenge,usb,&skip)) return 8;
    if(parse_request("RX1\n",challenge,usb,&skip)) return 9;
    return 0;
}
#ifdef RX_ENABLE_FIXTURE_TESTS
static int ack_self_test(void) {
    wchar_t base[MAX_PATH],root[MAX_PATH],folder[MAX_PATH],ack[MAX_PATH],part[MAX_PATH],evidence[MAX_PATH],index[11];
    const char *expected="RXR1\nfixture-only verified receipt\n";char data[512],actual[65],wanted[65];
    unsigned i;size_t n;
    if(!GetModuleFileNameW(NULL,base,MAX_PATH))return 20;
    n=wcslen(base);while(n&&base[n-1]!=L'\\')n--;if(!n)return 21;base[n-1]=0;
    if(!join(root,base,L"ack-fixtures")||!CreateDirectoryW(root,NULL))return 22;
    for(i=0;i<6;i++) {
        const char *old=i%3==0?"":i%3==1?"partial":expected;
        rx_decimal_w(index,i);
        if(!join(folder,root,index)||!CreateDirectoryW(folder,NULL)||!join(ack,folder,L"host-confirmed.txt"))return 23;
        if(RX_W(part,MAX_PATH,ack,L".part")<0)return 24;
        if(!new_file(i<3?ack:part,(const BYTE*)old,(DWORD)strlen(old)))return 25;
        if(!publish_ack(ack,expected)||!read_small(ack,data,sizeof(data))||strcmp(data,expected))return 26;
        if(!(i==2)) {
            if(RX_W(evidence,MAX_PATH,i<3?ack:part,L".interrupted.0")<0)return 27;
            if(!hash_file(evidence,actual)||!hash_handle(INVALID_HANDLE_VALUE,(const BYTE*)old,(DWORD)strlen(old),wanted)||strcmp(actual,wanted))return 28;
        }
        if(!publish_ack(ack,expected))return 29;
    }
    return 0;
}
#endif
static HWND control(const wchar_t *kind,const wchar_t *text,DWORD style,int x,int y,int width,int height,int id) {
    HWND h=CreateWindowExW(0,kind,text,WS_CHILD|WS_VISIBLE|style,x,y,width,height,window,(HMENU)(INT_PTR)id,instance,NULL);
    SendMessageW(h,WM_SETFONT,(WPARAM)font,TRUE);return h;
}
static LRESULT CALLBACK procedure(HWND h,UINT message,WPARAM w,LPARAM l) {
    switch(message) {
    case WM_CREATE:
        window=h;font=CreateFontW(-18,0,0,0,FW_NORMAL,FALSE,FALSE,FALSE,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Microsoft YaHei UI");
        title_font=CreateFontW(-30,0,0,0,FW_SEMIBOLD,FALSE,FALSE,FALSE,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Microsoft YaHei UI");
        {HWND title=control(L"STATIC",L"安装 ZX300 Remix",0,28,25,570,48,0);SendMessageW(title,WM_SETFONT,(WPARAM)title_font,TRUE);}
        control(L"STATIC",L"Windows 固件安装器 · 保留 Sony 系统",0,30,81,570,30,0);
        control(L"STATIC",L"1  用 USB 连接播放器并开启 USB 存储\n2  选择备份方式，检测设备\n3  安装后保持连接，等待播放器重启和结果核验",0,30,130,570,90,0);
        skip_box=control(L"BUTTON",L"跳过完整系统分区备份（仍保留被替换文件备份）",BS_AUTOCHECKBOX|WS_TABSTOP,30,230,580,30,ID_SKIP);
        detail_label=control(L"STATIC",L"默认备份系统分区。账号、配对信息与备份保存在本地。",0,30,265,580,45,0);
        status_label=control(L"STATIC",L"尚未检测播放器。检测不会触发固件更新。",0,30,325,580,62,0);
        progress=control(PROGRESS_CLASSW,L"",0,30,398,580,18,0);SendMessageW(progress,PBM_SETRANGE32,0,100);
        check_button=control(L"BUTTON",L"检测播放器",BS_PUSHBUTTON|WS_TABSTOP,30,445,150,42,ID_CHECK);
        install_button=control(L"BUTTON",L"安装 Remix",BS_DEFPUSHBUTTON|WS_TABSTOP,195,445,160,42,ID_INSTALL);EnableWindow(install_button,FALSE);
        control(L"BUTTON",L"打开本地记录",BS_PUSHBUTTON|WS_TABSTOP,430,445,180,42,ID_FOLDER);return 0;
    case WM_COMMAND:
        if(LOWORD(w)==ID_FOLDER) {if(initialize_paths()) ShellExecuteW(h,L"open",home,NULL,NULL,SW_SHOWNORMAL);return 0;}
        if(LOWORD(w)==ID_SKIP&&!busy) {state=RX_IDLE;EnableWindow(install_button,FALSE);SetWindowTextW(status_label,L"备份选项已更改，请重新检测设备。 ");return 0;}
        if((LOWORD(w)==ID_CHECK||LOWORD(w)==ID_INSTALL)&&!InterlockedCompareExchange(&busy,1,0)) {
            HANDLE thread;skip_system=SendMessageW(skip_box,BM_GETCHECK,0,0)==BST_CHECKED;
            if(LOWORD(w)==ID_INSTALL&&rx_step(&state,RX_CLICK_INSTALL)!=RX_STAGE) {InterlockedExchange(&busy,0);return 0;}
            EnableWindow(check_button,FALSE);EnableWindow(install_button,FALSE);EnableWindow(skip_box,FALSE);
            thread=CreateThread(NULL,0,LOWORD(w)==ID_CHECK?detect_worker:install_worker,NULL,0,NULL);
            if(thread) CloseHandle(thread);else {InterlockedExchange(&busy,0);PostMessageW(h,WM_RX_STOPPED,0,0);}
        } return 0;
    case WM_RX_STATUS: SetWindowTextW(status_label,(const wchar_t*)l);free((void*)l);SendMessageW(progress,PBM_SETPOS,w,0);return 0;
    case WM_RX_READY: EnableWindow(install_button,TRUE);return 0;
    case WM_RX_STOPPED: EnableWindow(check_button,TRUE);EnableWindow(skip_box,state==RX_IDLE||state==RX_READY);return 0;
    case WM_CTLCOLORSTATIC:
    case WM_CTLCOLORBTN:
        SetBkMode((HDC)w,TRANSPARENT);SetTextColor((HDC)w,GetSysColor(COLOR_WINDOWTEXT));
        return (LRESULT)GetSysColorBrush(COLOR_WINDOW);
    case WM_CLOSE:
        if(busy&&state!=RX_WAITING) {MessageBoxW(h,L"正在处理安装任务。请等待结束，不要断开 USB。",L"安装进行中",MB_OK|MB_ICONINFORMATION);return 0;}
        if(busy&&MessageBoxW(h,L"关闭窗口不会停止播放器更新。请继续保持 USB 连接；重新打开可核验原事务。现在关闭窗口？",L"仍在等待设备结果",MB_YESNO|MB_ICONINFORMATION)!=IDYES) return 0;
        DestroyWindow(h);return 0;
    case WM_DESTROY: DeleteObject(font);DeleteObject(title_font);PostQuitMessage(0);return 0;
    } return DefWindowProcW(h,message,w,l);
}
int WINAPI wWinMain(HINSTANCE inst,HINSTANCE previous,PWSTR args,int show) {
    WNDCLASSW cls;MSG msg;INITCOMMONCONTROLSEX controls={sizeof(controls),ICC_PROGRESS_CLASS};
    (void)previous;instance=inst;
    if(!wcscmp(args,L"--self-test")) return self_test();
#ifdef RX_ENABLE_FIXTURE_TESTS
    if(!wcscmp(args,L"--ack-self-test")) return ack_self_test();
    if(!wcscmp(args,L"--pipe-self-test"))return helper_test();
    if(!wcscmp(args,L"--pipe-child"))return helper_child();
    if(!wcscmp(args,L"--pipe-sleep")){Sleep(3000);return 0;}
#endif
    preview=!wcscmp(args,L"--preview");
    SetProcessDPIAware();InitCommonControlsEx(&controls);ZeroMemory(&cls,sizeof(cls));
    cls.lpfnWndProc=procedure;cls.hInstance=inst;cls.hCursor=LoadCursorW(NULL,IDC_ARROW);
    cls.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);cls.lpszClassName=L"ZX300RemixNativeInstaller";
    if(!RegisterClassW(&cls)) return 2;
    window=CreateWindowW(cls.lpszClassName,L"ZX300 Remix 安装器",WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX,CW_USEDEFAULT,CW_USEDEFAULT,660,550,NULL,NULL,inst,NULL);
    if(!window) return 2;ShowWindow(window,show);UpdateWindow(window);
    while(GetMessageW(&msg,NULL,0,0)>0) {if(!IsDialogMessageW(window,&msg)) {TranslateMessage(&msg);DispatchMessageW(&msg);}}
    return (int)msg.wParam;
}

/* Explicit Win32 entry: bypass the toolchain's UCRT-dependent startup. */
void __cdecl rx_entry(void) {
    int count=0,result=2;LPWSTR *argv=CommandLineToArgvW(GetCommandLineW(),&count);
    if(argv&&count>=1&&count<=2) result=wWinMain(GetModuleHandleW(NULL),NULL,count==2?argv[1]:L"",SW_SHOWDEFAULT);
    if(argv)LocalFree(argv);
    ExitProcess((UINT)result);
}
