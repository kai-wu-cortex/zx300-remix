#!/usr/bin/env python3
"""Build a universal SwiftUI .app with relocatable, pinned Python and ADB.

Uses ad-hoc signatures for this community release. Developer ID signing and
notarization are separate distribution steps; no host security policy changes.
"""
from pathlib import Path, PurePosixPath
import argparse, hashlib, json, os, plistlib, posixpath, shutil, subprocess, sys, tarfile, tempfile, zipfile
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'installer'))
from first_install.archive import download, file_sha
sys.path.insert(0, str(ROOT / 'scripts'))
from offline_payload import stage_offline
VERSION = '0.5.7'
APP_NAME = 'ZX300 Remix Installer.app'


def extract_python(archive, dest):
    with tarfile.open(archive) as tar:
        members = tar.getmembers()
        if sum(m.size for m in members) > 512 * 1024 * 1024:
            raise ValueError('Oversized runtime')
        for m in members:
            parts = PurePosixPath(m.name).parts
            if not parts or parts[0] != 'python' or '..' in parts or '\\' in m.name:
                raise ValueError('Unsafe runtime path')
            if m.issym():
                target = posixpath.normpath(posixpath.join(posixpath.dirname(m.name), m.linkname))
                if m.linkname.startswith('/') or not target.startswith('python/'):
                    raise ValueError('Unsafe runtime symlink')
            elif not (m.isfile() or m.isdir()):
                raise ValueError('Unsupported runtime entry')
            m.mode &= 0o777
        # Locked upstream archive; all member/link destinations validated above.
        tar.extractall(dest, members=members)


def build(out, cache, archive=True):
    if sys.platform != 'darwin': raise ValueError('A macOS Xcode toolchain is required')
    out.mkdir(parents=True, exist_ok=True)
    app = out / APP_NAME
    lock = json.loads((ROOT / 'installer/macos/runtime.lock.json').read_text())
    payloads = {name: download(s['url'], s['sha256'], cache) for name, s in lock.items()}
    if app.exists(): shutil.rmtree(app)
    resources = app / 'Contents/Resources'; resources.mkdir(parents=True)
    (resources / 'runtime').mkdir()
    binaries = app / 'Contents/MacOS'; binaries.mkdir()
    with tempfile.TemporaryDirectory(prefix='zx300-mac-build-') as tmp:
        tmp = Path(tmp)
        compiled = []
        for arch in ['arm64', 'x86_64']:
            binary = tmp / ('ZX300Installer-' + arch)
            subprocess.run(['xcrun', 'swiftc', '-swift-version', '5', '-target', arch + '-apple-macosx13.0', '-parse-as-library', '-O', str(ROOT / 'installer/macos/ZX300Installer.swift'), '-o', str(binary)], check=True)
            compiled.append(str(binary))
            dest = tmp / arch; dest.mkdir()
            extract_python(payloads['python-' + arch], dest)
            shutil.move(str(dest / 'python'), str(resources / ('runtime/python-' + arch)))
        subprocess.run(['xcrun', 'lipo', '-create'] + compiled + ['-output', str(binaries / 'ZX300Installer')], check=True)
        iconset = tmp / 'AppIcon.iconset'
        subprocess.run(['xcrun', 'swift', str(ROOT / 'installer/macos/MakeIcon.swift'), str(iconset)], check=True)
        subprocess.run(['/usr/bin/iconutil', '-c', 'icns', str(iconset), '-o', str(resources / 'AppIcon.icns')], check=True)
    with zipfile.ZipFile(payloads['adb']) as z:
        for name in ['adb', 'NOTICE.txt', 'source.properties', 'lib64/libc++.dylib']:
            p = resources / 'runtime/adb' / name; p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(z.read('platform-tools/' + name)); p.chmod(0o755 if name == 'adb' else 0o644)
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    for name in filter(None, tracked):
        if name in ['README.md', 'Agent_Install_Gudie.md', 'LICENSE'] or name.startswith(('installer/', 'docs/', 'LICENSES/')):
            p = resources / name; p.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT / name, p)
    for name in ['installer/macos_backend.py', 'installer/first_install/services.py', 'installer/device_text.py', 'docs/MACOS.md']:
        if not (resources / name).is_file(): raise ValueError('Add new source files to git before packaging: ' + name)
    stage_offline(resources)
    info = {'CFBundleExecutable': 'ZX300Installer', 'CFBundleIdentifier': 'org.zx300remix.installer', 'CFBundleName': 'ZX300 Remix Installer', 'CFBundleDisplayName': 'ZX300 Remix 安装器', 'CFBundlePackageType': 'APPL', 'CFBundleShortVersionString': VERSION, 'CFBundleVersion': '1', 'LSMinimumSystemVersion': '13.0', 'NSPrincipalClass': 'NSApplication', 'NSHighResolutionCapable': True, 'CFBundleDevelopmentRegion': 'zh_CN', 'NSHumanReadableCopyright': 'ZX300 Remix contributors. Experimental community installer.'}
    (app / 'Contents/Info.plist').write_bytes(plistlib.dumps(info))
    info['CFBundleIconFile'] = 'AppIcon'
    (app / 'Contents/Info.plist').write_bytes(plistlib.dumps(info))
    # Sign every real Mach-O inside-out; never follow executable symlinks.
    magic = {b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca', b'\xfe\xed\xfa\xcf'}
    for p in sorted(app.rglob('*')):
        if p.is_file() and not p.is_symlink():
            with p.open('rb') as f: header = f.read(4)
            if header in magic:
                subprocess.run(['codesign', '--force', '--sign', '-', '--timestamp=none', str(p)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    manifest = {'version': VERSION, 'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(), 'runtime': lock, 'files': {p.relative_to(resources).as_posix(): file_sha(p) for p in sorted(resources.rglob('*')) if p.is_file() and not p.is_symlink()}}
    (resources / 'bundle-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    subprocess.run(['codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)
    subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
    # Execute only environment self-test. Never issue ADB devices/USB commands.
    subprocess.run([str(binaries / 'ZX300Installer'), '--self-test'], check=True, timeout=120)
    if archive:
        path = out / ('zx300-remix-macos-universal-' + VERSION + '.zip')
        if path.exists(): path.unlink()
        subprocess.run(['/usr/bin/ditto', '-c', '-k', '--keepParent', '--norsrc', str(app), str(path)], check=True)
        (out / 'SHA256SUMS').write_text(file_sha(path) + '  ' + path.name + '\n')
        print(path, path.stat().st_size, 'bytes')
    print('APP:', app)
    return app


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=ROOT / 'dist' / VERSION)
    p.add_argument('--cache', type=Path, default=ROOT / 'build/macos-runtime/cache')
    p.add_argument('--no-archive', action='store_true')
    a = p.parse_args(); build(a.out, a.cache, not a.no_archive)
