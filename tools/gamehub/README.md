# Experimental modular game hub / 独立小游戏中心
This is an opt-in developer add-on, **not part of the default Remix install or release packaging**. It contributes original game code only; it does not modify Sony's audio stack, cloud player, DSEE, firmware, the native launcher binary or Wiliwili. No model, ROM, device backup or proprietary assets are distributed.

## Features
- A game-center shortcut in an unused library cell beside Wiliwili; if no free cell is found it stays hidden.
- Independent QtQuick 2.3 modules: number merge (2048-style), Block Drop, Snake, Sudoku, Mine Field and classic 4×5 Huarong sliding blocks.
- Swipes on the board instead of directional buttons; number merge has pooled tile animations and undo.
- A small, no-std scalar Rust packed-board number-merge engine, compiled for WebAssembly and transpiled with Binaryen wasm2js. It does **not** install a native Rust daemon, shared library or runtime plugin.
- Lazy game loading; closing a game releases its Loader and pauses timers. Session data are retained during the same UI lifetime (not across device restarts).
- Hot-load recovery with absolute paths, detailed component error strings and a byte-identical, SHA-addressed fallback path for the number-merge module; no forced reboot.

## Build (developer preview)
Required on the development host: Python 3, Node.js, Rust 2021 with the `wasm32-unknown-unknown` target, and Binaryen's `wasm2js`. Use a compatible toolchain with the allocation-only Binaryen output pattern verified by `build.py`; an unfamiliar pattern fails closed rather than emulating arbitrary WebAssembly memory.

From the repository root:

```sh
rustup target add wasm32-unknown-unknown
bash tools/gamehub/build.sh /tmp/zx300-gamehub-build
python3 tools/gamehub/test_source.py
```

The build runs native Rust unit tests and 12,000 direction-case tests against the **actual transpiled** game engine. It writes seven independent QML files to `/tmp/zx300-gamehub-build/games/` plus the SHA-addressed fallback and a SHA-256 manifest. The Rust engine is inserted from the build into `Merge2048.qml.in`; there is no test implementation or generated proprietary input committed to the repository.

Optional desktop Qt 5/PyQt5 smoke test:

```sh
QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software python3 tools/gamehub/test_qml.py /tmp/zx300-gamehub-build/games
```

The generated `SonyWiliEntry.qml` contains only the shortcut and a loader. The standard repository builder already supports an optional entry overlay:

```sh
python3 tools/build_sony_cloud_script.py --wili-entry /tmp/zx300-gamehub-build/SonyWiliEntry.qml --output /tmp/zx300-gamehub-build/sony-cloud-body.js
```

## Integration and review
A maintainer-reviewed opt-in device deployment can place the built `games/` files in `/contents/zx300-games/` (including the hidden fallback directory) and use the generated UI script with the standard source-install workflow and backup, hash, model, space and playback-idle checks. **This PR does not change the installation manifests or authorize a direct system-file write.** Do not run old one-click firmware installers or overwrite an existing customized UI. The existing UI injection mechanism should refresh the changed fingerprint; no kernel reboot is required for the tested earlier addon.

The existing modular addon and its R2 physical-path recovery were tested successfully by the contributor on a ZX300A. Earlier local tests covered loading/unloading, gesture input, undo and session restore; a BFS found a 90-swipe solution to the classic Huarong board, replayed in QML. Earlier staged update/rollback and recovery transactions were exercised using a simulated ADB. This source-level consolidation and the latest upstream integration have **not** yet been built with Rust/Binaryen or tested on hardware in this checkout; they are proposed for review, not represented as a production release. `test_source.py` validates the source structure and patching without device access.

## License
Original adaptation and game logic in this directory are MIT, under the repository's existing LICENSE. No upstream Sony UI source is copied here; the explicit developer build combines the new launcher with the checked-out open-source Wiliwili entry adaptation.
