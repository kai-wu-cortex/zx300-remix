# macOS runtime and GUI

The native SwiftUI/AppKit interface and installer backend are project source.
The application includes both arm64 and x86_64 Python runtimes, plus Google's
universal macOS ADB. Exact archives and hashes are locked in
`installer/macos/runtime.lock.json`.

- CPython 3.14.10, python-build-standalone 20261201, install-only stripped builds:
  <https://github.com/astral-sh/python-build-standalone/releases/tag/20261201>.
  Python's license remains in each runtime's `lib/python3.14/LICENSE.txt`.
  All accompanying pip/vendor notices remain in their upstream locations. The
  included certifi CA bundle is used for HTTPS by the installer process only.
- Additional Python native dependency notices are in `PYTHON-STANDALONE/`.
  These are copied verbatim from `python/licenses/` in the same release's
  `cpython-3.14.10+20261201-aarch64-apple-darwin-pgo+lto-full.tar.zst`, SHA256
  `13d37d7bbf79bc42910e4a33e59e2c277ff83369da4246fcfbdea159daa066b5`.
  Some notices cover optional build components not loaded by this installer.
- Android Debug Bridge 37.0.3:
  <https://developer.android.com/tools/releases/platform-tools>.
  `runtime/adb/NOTICE.txt` and `source.properties` are preserved. Only adb and its
  packaged libc++ library are included; no fastboot, Android images or drivers.

Bundled native executables/libraries are re-signed ad-hoc for relocation and
bundle integrity; there is no Developer ID identity or notarization ticket.
No firmware, Apple UI assets, user media, device backups or account data are
embedded in the App. Remix application payloads retain their separate licenses
and are downloaded with pinned checksums after the user starts preparation.
