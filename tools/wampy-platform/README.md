# Rebuilding the reviewed Wampy Qt platform plugin

This directory contains a public-source patch, fixed input identifiers, and
normal shared-object termination glue. It contains no player image, Sony shared
libraries, credentials, device identity, or installation history.

`../build_wampy_platform.py` is an offline build entry. It never discovers or
accesses a player, starts playback, installs a plugin, or edits a firmware
profile. Its result is a candidate requiring separate runtime and GUI review.

## Fixed sources and tools

- Wampy: `unknown321/wampy`, commit
  `af5b6ae40fb297d82544e7ce6e9772e5cc2827a3`. Only the exact Git blobs in
  `sources.json` are consumed, including the original EGL/GLES2/KHR headers.
- Qt: Sony's published Qt 5.3.2 GPL source archive, identified by SHA-256 in
  `sources.json`. Qtbase/Qtdeclarative source files are extracted locally without
  running archive scripts. Qt's distributed full-feature qconfig template is
  copied explicitly; the reviewed EGLFS platform configuration is in the build
  command. This is not a claim to possess Sony's original generated SDK config.
- Protobuf: `protocolbuffers/protobuf`, commit
  `f0dc78d7e6e331b8c6bb2d5283e06aa26883ca7c` (3.21.12). Its source archive,
  and matching host protoc are pinned. The builder reads the two fixed upstream
  CMake source lists as data, compiles all 84 library units with the same ARM
  toolchain, and records the resulting static archive. It does not run CMake or
  consume a precompiled ARM protobuf library.
- Zig 0.14.1 package: both the archive and every unpacked compiler/runtime/header
  file are verified. Qt 5.3.2 moc/rcc and protoc are supplied explicitly and
  checked against the reviewed tool hashes.
- Matching runtime shared libraries are supplied in a separate local directory.
  All six hashes are checked. They are not copied into this source repository.

Host tools and the source archives must be built or obtained from their
identified public sources before this command. A changed tool or runtime is a
new build profile requiring review, not a reason to update hashes blindly.

## Build

Commit the actual builder, this policy, C lifecycle source, and source patch to
the project first. Keep their working-tree bytes identical to that commit (LF
line endings). Pass directories and files explicitly; no author-specific path
or environment variable is required:

```text
python tools/build_wampy_platform.py \
  --source-repository <project-checkout> \
  --wampy-source <pinned-wampy-checkout> \
  --qt-archive <Sony-Qt-5.3.2-source.tar.gz> \
  --protobuf-archive <pinned-protobuf-source.tar.gz> \
  --zig <Zig-0.14.1/zig> --zig-archive <matching-Zig-package.zip> \
  --moc <Qt-5.3.2-moc> --rcc <Qt-5.3.2-rcc> --protoc <protobuf-3.21.12-protoc> \
  --runtime-libs <matching-runtime-library-directory> \
  --out <new-empty-build-directory> --jobs 3
```

The initial fixed host-tool profile is Windows. The displayed continuation
syntax is illustrative; PowerShell callers should use an argument array or
PowerShell's own continuation syntax. Supporting another host toolchain means
reviewing and pinning that host's actual generated tools.

The output directory must not already exist. Failure preserves its source,
command and compiler logs. No old output is deleted or reused as a cache entry.
Zig's compiler caches are restricted to that new build directory.

## Evidence and lifecycle boundaries

The builder records the real project commit/tree, exact patching without fuzz,
all generation/compile/link commands, compiler dependency reports, and complete
input hashes before and after compilation. It also re-enumerates all five source,
generated and compiler directories to reject added or removed implicit inputs.
It rejects a dependency outside that set or a changed input. Compiler file/debug
prefix mappings remove local checkout/build/toolchain paths from generated
strings; the stripped result is checked for those path prefixes. This fixed
toolchain procedure is not a promise of byte identity across compiler versions.
Both the unstripped diagnostic library and the stripped
candidate are retained. Stripping must preserve every allocated ELF section.

Only `qt_plugin_instance` and `qt_plugin_query_metadata` are exported. Static
protobuf/libc++ symbols remain local, and no C++ standard-library types are
accepted as unresolved imports. The normal `__cxa_atexit`/`__cxa_finalize`
registration APIs remain libc imports. `dso_lifecycle.c` supplies the termination
step absent from this Zig shared-library link: registered C++ destructors run
before dlclose unmaps their code. Removing dlclose or ignoring process exit
errors is not an accepted substitute.

`candidate.json`, `link.json` and `elf.json` are build results. The script does
**not** manufacture a passing loader report, review report or `platform-build.json`.
An independent loader test must bind the exact stripped candidate and return
normally after unload; QPA instantiation and repeated Sony GUI startup remain
separate acceptance. A successful no-instance load does not prove that playback,
DSEE, streaming, or every Sony object lifetime works.

The source patch schedules complete server construction on Qt's owner thread,
uses deferred model discovery, guards borrowed QObject lifetimes, frees closed
clients, and marshals incoming callbacks to their owner thread. Its wire/shared
memory layouts remain unchanged. It does not replace Sony's audio library or
claim that a full SoundService online session has been validated.
