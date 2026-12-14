"""Exercise the real double-click entry points without volumes, UI or an updater."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import native_pe
from windows_compat import compiler


@unittest.skipUnless(os.name == 'nt' and os.getenv('ZX300_TEST_CC'), 'Windows Zig fixture')
class LaunchFeedback(unittest.TestCase):
    def build(self, folder, unified):
        native = ROOT / 'installer/native'
        shutil.copyfile(native/'sony_bridge.c', folder/'bridge.c')
        # Exercise production entry points with a fake user profile, no
        # live drive enumeration and no ability to spawn a child process.
        (folder/'windows.c').write_text(f'''#include "{(native/'windows.c').as_posix()}"
#define extract_tool() 1
#define IsUserAnAdmin() absent(L"simulate-denied")
static int intercept(const wchar_t *message) {{
    DWORD n;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE),message,(DWORD)wcslen(message)*2,&n,NULL);
    return IDOK;
}}
#define MessageBoxW(owner,message,title,flags) intercept(message)
''',encoding='utf-8')
        protected = folder/'fixture.bin'
        protected.write_bytes(b'fixture')
        (folder/'fixture.h').write_text('''#define RX_PACKAGE_READY 1
#define RX_PACKAGE_ID "0000000000000000"
#define RX_PACKAGE_SHA "'''+('0'*64)+'''"
#define RX_MANIFEST_SHA RX_PACKAGE_SHA
#define RX_SUPERSEDED_SHA ""
#define RX_USB_SHA ""
#define RX_MODEL "0x23000004"
#define RX_NEED_SKIP 0ULL
#define RX_NEED_FULL 0ULL
#define RX_SONY_SKIP 0
#define RX_SONY_FILES {L"fixture.bin","'''+hashlib.sha256(protected.read_bytes()).hexdigest()+'''"}
#define RX_COMMITTED_HASH RX_PACKAGE_SHA
#define RX_STOCK_POLICY L" "
#define GetLogicalDrives() 0
#define CreateProcessW(...) FALSE
#define SHGetFolderPathW(a,b,c,d,p) (GetCurrentDirectoryW(MAX_PATH,p) ? S_OK : E_FAIL)
''',encoding='ascii')
        args = compiler(os.environ['ZX300_TEST_CC'],folder/'bridge.c')
        args += ['-I',str(native),'-DRX_PACKAGE_HEADER="'+(folder/'fixture.h').as_posix()+'"',
                 '-Wno-unused-function','-Wno-unused-parameter']
        if unified:
            (folder/'routes.h').write_text('''static const rx_route rx_routes[]={
{1,L"0000000000000000",L"","",NULL,0}};
#define RX_COUNT 1u
''',encoding='ascii')
            args += ['-DRX_UNIFIED','-DRX_ROUTE_TABLE="'+(folder/'routes.h').as_posix()+'"']
        exe = folder/'simulation.exe'
        subprocess.run(args+['-o',str(exe)],check=True,timeout=180)
        imports = {n for names in native_pe.inspect(exe)['symbols'].values() for n in names}
        self.assertFalse(imports & {'GetLogicalDrives','SHGetFolderPathW','MessageBoxW','CreateProcessW'})
        return exe

    def check_launch(self,unified):
        with tempfile.TemporaryDirectory(prefix='rx-feedback-') as name:
            folder=Path(name)
            exe=self.build(folder,unified)
            def invoke(*args):
                proc=subprocess.run([str(exe),*args],capture_output=True,cwd=folder,timeout=12)
                return proc.returncode,proc.stdout.decode('utf-16le')
            self.assertEqual(invoke('--self-test'),(0,''))
            self.assertEqual(invoke('--host-check'),(0,''))
            (folder/'simulate-denied').touch()
            code,warning=invoke()
            self.assertEqual(code,30)
            self.assertIn('管理员权限',warning)
            self.assertNotIn('sony-bridge.log',warning)
            (folder/'simulate-denied').unlink()
            code,warning=invoke()
            self.assertEqual(code,37 if unified else 40)
            self.assertEqual(warning.count('USB 大容量存储'),1)
            self.assertIn('未启动 Sony',warning)
            log=folder/'ZX300-Remix'/'0000000000000000'/'sony-bridge.log'
            self.assertIn(str(log),warning)
            self.assertIn('USB 大容量存储',log.read_text(encoding='utf-8'))
            self.assertFalse(list(folder.rglob('*intent*')))
            self.assertFalse(list(folder.rglob('*.request*')))
            # A local journal must take precedence over new USB discovery.
            if unified:
                intent=log.parent/'0000000000000000'/'journal.json'
                intent.mkdir(parents=True)
            else:
                intent=log.parent/'sony-launch-intent.txt'
                intent.write_bytes(b'incomplete')
            code,warning=invoke()
            self.assertEqual(code,36 if unified else 40)
            self.assertIn('更新请求',warning)
            self.assertNotIn('USB 大容量存储',warning)
            if unified:
                self.assertTrue(intent.is_dir())
            else:
                self.assertEqual(intent.read_bytes(),b'incomplete')

    def test_standalone(self):
        self.check_launch(False)

    def test_router(self):
        self.check_launch(True)
