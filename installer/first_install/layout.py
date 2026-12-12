"""Fixed ownership boundaries. Never accept arbitrary destinations from a ZIP."""
from pathlib import PurePosixPath
SYSTEM_ROOTS = ['system/vendor/rockbox-zx300', 'system/vendor/sony/fonts-zx300']
CONTENT_ROOTS = ['contents/.wiliwili-zx300', 'contents/.astrapod-zx300/fonts-r14']
SYSTEM_FILES = ['system/vendor/sony/bin/ZX300NativeUI','system/vendor/sony/bin/ZX300NativeUI.mode',
 'system/vendor/sony/lib/libzx300_display_r7.so','system/vendor/sony/lib/libzx300_pacing.so']
WAMPY='system/vendor/unknown321/bin/wampy'
APPCFG='system/vendor/sony/bin/HgrmMediaPlayerApp.appcfg'
ORIGINALS=[WAMPY,APPCFG]
ROOTS=SYSTEM_ROOTS+CONTENT_ROOTS
REQUIRED=['system/vendor/rockbox-zx300/'+n for n in ['launcher','supervisor','payload.tar.gz','run.sh',
 'sony-cloud-body.js','sony-cloud-entry.sh','sony-qt-probe-patch','sony-probe-send','wiliwili-controller',
 'wiliwili-network-probe','network/client','network/cloud-music','network/cloud-player','network/state',
 'network/btmw-handoff','network/networkctl.sh','network/service.sh','network/restore.sh','network/watchdog.sh',
 'network/worker.sh','network/dhcp-hook.sh','network/stream_power.sh','network/ca.pem']]+SYSTEM_FILES+[WAMPY,
 'system/vendor/sony/fonts-zx300/NotoSansCJKsc-Regular.otf',
 'contents/.wiliwili-zx300/wiliwili','contents/.wiliwili-zx300/ca.pem','contents/.wiliwili-zx300/alsa.conf',
 'contents/.astrapod-zx300/fonts-r14/26-noto-sans-medium.pbf']
MODEL_IDS={'0x23000004':'NW-ZX300A','0x23000006':'NW-ZX300','0x23000007':'NW-ZX300'}
HASHES={
 '/system/vendor/sony/plugins/platforms/libqeglfs.so':'d7aab403c763b7e90e137c4eef31087853bbe00464c0308b4aa8a8fe03cc83e6',
 '/system/vendor/sony/lib/libBtMw.so':'4d07f1c1080135253be96868a25ae7e6ae7694d73999a0a424d45f8081e1ef2e',
 '/system/vendor/sony/lib/libSoundServiceFw.so':'0ad23b67b38b6766c846485d3783650405ab87c6704a1af2951dc04d707d6bfc',
}
def allowed(path):
 p=PurePosixPath(path)
 if str(p)!=path or p.is_absolute() or '..' in p.parts or any(not part for part in path.split('/')):return False
 if any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/._+-' for c in path):return False
 return path in SYSTEM_FILES+[WAMPY] or any(path.startswith(r+'/') for r in ROOTS)

WAMPY_SHA256='d9837960e1c17adb9b205c80f36f8513f3c402abae99f598202e3aa6ec61c22d'
RADIO_MD5={'/system/bin/mtkbt':'dace380f89f0457688be1cf2ac50fb57','/system/lib/libbtdrv.so':'8fdb86502ab8515eb02852d6cb4f1a87'}
