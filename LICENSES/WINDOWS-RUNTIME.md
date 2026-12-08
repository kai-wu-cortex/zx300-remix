# Portable Windows runtime

The Windows release bundles unmodified upstream executable binaries; their
versions, HTTPS sources and SHA256 hashes are in
`installer/windows/runtime.lock.json`. They are not committed to this repository.

- CPython 3.14.10 Windows x64 embeddable distribution, from the Python Software
  Foundation: <https://www.python.org/downloads/release/python-31410/>.
  Its complete `LICENSE.txt`, including bundled dependency notices, is retained
  at `runtime/python/LICENSE.txt`. The only changed upstream file is
  `python314._pth`, restricting imports to the bundled standard library and this
  installer's directory. No pip, site initialization or global installation.
- Android Debug Bridge 37.0.3 from Google's platform-tools Windows archive:
  <https://developer.android.com/tools/releases/platform-tools>.
  Only `adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`, `source.properties` and the
  complete upstream `NOTICE.txt` are included in `runtime/adb`. ADB and its
  bundled open-source components retain their upstream Apache/BSD/MIT and other
  notices; see that file. No fastboot, Google APIs or Android images are included.
  The separate pinned WinUSB backup/ADB driver components are documented in
  [WINDOWS-BACKUP.md](WINDOWS-BACKUP.md).
  AOSP sources: <https://android.googlesource.com/platform/packages/modules/adb/>.

Other Remix components retain the separate licenses described in the root
LICENSE. v0.4.2 and later platform installers include the pinned application,
ARM runtime and Wampy dependencies. Installation does not download dependencies.
The v0.5.0 Windows GUI also includes the backup/driver components. These packages
are application/bootstrap installers, not complete Sony system images.
