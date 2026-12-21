# Sony control lifecycle regression

Run on the Windows development host with existing Python, Zig, Rust (Windows
GNU host plus ARMv7 hard-float target), and cJSON. These are build/test inputs;
the runner does not install dependencies or contact a device.

```powershell
python tests/test_sony_control_lifecycle.py `
  --build C:/local-build/sony-control-fresh `
  --zig C:/tools/zig/zig.exe `
  --rustc C:/tools/rust/bin/rustc.exe `
  --cjson C:/tools/cJSON `
  --arm-link
```

Replace the paths with installed tools. The output directory must not exist
and must be outside the repository. `--source` can explicitly select another
checkout. Nothing in the runner depends on an author's workspace path.

The runner builds real `rust-lite/policy.rs` and executes its Sony worker
tests. The C fixture extracts the current production parent/controller
functions into a translation unit with deterministic OS-call doubles. It
covers Starting cancellation before/after READY, repeated cancellation,
invalid or expired readiness, revocation before indexing/bind/take, exact-child
exit/signal, acknowledgment/EOF, unchanged five-second deadlines and sanitized
diagnostics. The old cancellation implementation fails the first deferred
drain assertion; it must not be replaced with a test-only controller model.

When `sony_release_observer_test.c.in` is present, a second C suite compiles
the real observation headers and the current decoder/power/audio/exit-barrier
predicates. It covers unknown/lost/reused input identity, pending input,
decoder descriptors and power cleanup, read errors versus idle, stale or
reordered observations, generation changes, clock failure, and the distinction
between a historical exit completion and current physical observations.

`--arm-link` compiles and links complete catalog-enabled launcher and reader
ELFs against the same source, and checks ARM hard-float and interpreter fields.
It does not execute them. `logs/commands.json`, individual logs and
`logs/summary.json` preserve exact commands, outcomes, output hashes and source
input hashes. Inputs are rehashed at the end; a changed input fails the run.

These tests establish host logic and build integration only. They are not a
Sony/FUSE execution test, audio test, installed result, or proof of DSEE or
online playback. Never use a passing fixture as a live release observation.
