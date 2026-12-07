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
  notices; see that file. No fastboot, Google APIs, Android images or USB drivers
  are included. AOSP sources: <https://android.googlesource.com/platform/packages/modules/adb/>.

Other Remix components retain the separate licenses described in the root
LICENSE. The portable installer still downloads the pinned application/firmware
dependencies at installation time; it is not an offline firmware bundle.
