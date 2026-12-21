# Wampy QtCore runtime regression fixtures

These are standalone tests for owner-thread startup and the play-state callback
relay. They do not start Wampy, a GUI, audio, or an installer. The build script
only compiles; it does not use ADB, execute either binary, or fetch dependencies.

Use the already patched Wampy ARM directory containing `Provider.cpp` and
`OwnerThreadStart.h`, plus the same Qt 5.3 headers/library and host tools as the
platform candidate:

```text
python tests/wampy/build_runtime_tests.py --wampy-source <patched-Wampy-ARM-directory> --qt-headers <Sony-Qt-header-root> --qt-core <libQt5Core.so.5> --zig <zig-executable> --moc <Qt5.3-moc-executable> --out <new-output-directory>
```

The owner fixture includes the exact supplied production header. The callback
fixture extracts the actual `Provider::CurrentPlayState` and `OwnerPlayState`
definitions; it does not keep a second implementation. QtCore boundary fixtures
provide a synthetic scalar signal and a small status struct. Passing this test
does **not** prove compatibility with Sony's private `PlayState` signal ABI or
the full platform plugin.

For a separately authorized ARM runtime test, each generated binary has two
modes. Normal execution must exit 0 and print its
`*_ALWAYS_ON_PASS_AFTER_DESTRUCTION` marker. `--fail-check` must print
`CHECK_FAILED` and exit 90. The failure mode uses the same binary and runs before
creating Qt objects. It does not abort or generate a core dump. `CHECK` remains
active with `NDEBUG`; connection and thread-wait operations are explicit and
cannot disappear under release optimization. Normal success is reported only
after thread joining and all test-object destructors finish.

The manifest records selected source/tool/library hashes and exact commands;
the compiler also writes `.d` dependency files. It is a test build record, not
a complete toolchain attestation, runtime pass, or installation authorization.
