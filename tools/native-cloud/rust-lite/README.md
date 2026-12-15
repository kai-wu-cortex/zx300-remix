# Rust-Lite cache policy and tempo analysis

The default launcher policy gives the playing track priority over periodic
offline copies and speculative downloads. It can reduce the number of seamless
transitions when memory or bandwidth is tight. Set `ZX300_RUST_LITE=0` explicitly for a C-only diagnostic build.

With the normal native cloud build prerequisites, a Rust compiler with the
`armv7-unknown-linux-gnueabihf` target, and GNU readelf, run from the repository root

```sh
NATIVE_CLOUD_OUT="$PWD/build/r1" sh tools/build_native_cloud.sh
# Or, with the full first-install prerequisites from docs/BUILD.md
FIRST_NATIVE_OUT="$PWD/build/r1-first" sh scripts/build_first_install_native.sh
```

Both paths use `tools/native-cloud/build_launcher.sh`. Use a separate
output directory per configuration. Each Rust build runs the host policy
tests and checks the ARM launcher and `rust-lite/smoke` in its output directory for glibc requirements above 2.23 and dynamic
libgcc. Run the smoke binary on the target to check the C ABI before deploying
the launcher. It prints `RUST_ARM_SMOKE_OK` on success. No installer changes
are needed to build or run the host tests. CI runs the C service with the Rust
library and tests the ARM interface under QEMU. The CI cross compiler uses
the runner's sysroot. Deployment still requires the ZX300 toolchain, ABI
checks and separate device verification.

## Behavior

- The launcher samples `/proc/meminfo` at most once per two seconds during
  background work. The first valid sample uses the normal pressure threshold.
  After low memory is observed, a higher threshold is required to resume. Missing
  `MemFree` blocks work. Older kernels can omit `MemAvailable`, in which case
  the estimate uses free memory plus half of clean reclaimable cache.
- Under pressure, skip new periodic copies and cancel unfinished prefetches.
  Keep completed tracks available for handoff even while playback is buffering.
  Give a just-completed track priority over the next download. Explicit stop and track change
  still try to save completed audio.
- Start prefetch only in the last quarter (up to 30 seconds) of a track smaller
  than 48 MiB, after its state file reports completion and the producer and
  periodic copies have exited. Serialize periodic copies.

## Tempo parity

The analyzer copies the latest 800 onset values into chronological lag order
once per snapshot. It reuses prefix energies across the 71 candidate lags.
The scratch space is fixed (under 5 KiB for samples and energies), with no
heap allocation, retained buffer, threads or calls from the audio callback.
The C implementation remains the reference. `test_tempo.c` tests 600 inputs,
including ring wrap, partial history, silence, noise and periodic impulses.
CI checks the results on the host and ARM/QEMU. Timing is informational.

## Swap at startup

Both configurations run the same independent, model-checked launcher worker.
It only initializes the unused `/dev/block/zram0` when its device number
matches sysfs, its holders directory is empty and no swap is active.
The worker checks the kernel's configuration before formatting and reads
`/proc/swaps` after enabling. It never resets or disables swap. The 512 MiB
capacity is logical, backed by compressed RAM. No storage partition is used.
The pressure policy continues to count physical memory only. Check
`ZRAM_BOOT` in the launcher log. A failure is nonfatal and leaves the device
alone for the rest of that boot if it has already been configured. Create
`/data/rockbox-zx300/zram.disabled` to opt out on future boots. Removing
that marker enables the next boot attempt. Neither action changes live swap.

## Host integration test

On Linux, with the repository's pinned audio test dependencies, run

```sh
python3 scripts/prepare_audio_test_deps.py
src=tools/native-cloud/rust-lite
rustc --edition=2021 --test "$src/policy.rs" -o build/policy-test
build/policy-test
rustc --edition=2021 --crate-type staticlib -C panic=abort -C opt-level=s "$src/policy.rs" -o build/libpolicy.a
cc -std=c11 -O1 -DZX300_RUST_LITE -Ibuild/audio-test-deps tools/native-cloud/test_prefetch.c \
    build/audio-test-deps/cJSON.c build/audio-test-deps/qrcodegen.c "$src/eh_abort.c" \
    build/libpolicy.a -Wl,--gc-sections -ldl -lpthread -lm -lrt -o build/test-prefetch-lite
build/test-prefetch-lite
```
