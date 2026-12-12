# Native firmware installer implementation plan

> **For agentic workers:** Use superpowers:executing-plans to implement inline, with test-driven-development for each component.

**Goal:** Install and upgrade Remix through a Chinese desktop firmware updater, with the complete payload and transaction executed on the player.

**Architecture:** A bounded, chunked UPG carries immutable scripts and all application files. Recovery performs identity/interface/history admission and backup before writes; stock bootstrap hands off to an on-device first-boot transaction. Desktop frontends stage the checked UPG and explicit request, trigger once, then read the device receipt.

**Tech Stack:** Python build tools; pinned BusyBox/UPG firmware interfaces; native Windows desktop frontend; Mac frontend and firmware transport.

**Spec:** `docs/OFFICIAL_STYLE_INSTALLER.md`

## Global constraints

- Preserve Sony and all old transactions; no model/hash/transaction bypass.
- Complete system backup by default; explicit skip must be recorded; replaced-file backup remains mandatory.
- Windows 7 SP1 x64 is a required test target, not a compatibility claim inferred from compilation.
- No user account, pairing material or device backup in source, packages or remote services.
- Keep AstraPod work on main untouched. Keep Sony binaries local.

## Review focus

- Corrupted or reordered chunks must fail before extraction or system writes (task 1).
- A previous partial transaction must not be overwritten, including after power loss (task 2).
- Device changes after staging and wrong recovery interfaces must refuse installation (task 2).
- USB disappearance, updater exit and timeout must not become a successful receipt (task 3).
- Non-ASCII paths, read-only destination, multiple devices and repeated clicks must not trigger twice (task 3).

## Task 1: bounded firmware payload

Files: `tools/sony_upg.py`, `tools/firmware_payload.py`, `tests/test_firmware_payload.py`, `tests/test_sony_upg.py`.

- [x] Test explicit larger container bounds while retaining existing default limits and all integrity checks.
- [x] Implement deterministic validated archives and bounded UPG chunks, with sizes/hashes for every chunk and full archive.
- [x] Test reconstruction, corruption, extra members, unsafe destinations and truncation; run the actual generated extraction script in isolated fixtures.
- [x] Commit the tested component (`3f7a1e5`).

## Task 2: self-contained device transaction

Files: `tools/standalone_firmware.py`, `installer/firmware/device/`, `tests/test_standalone_firmware.py`; reuse the pinned bootstrap and existing file transaction interfaces.

- [ ] Test stock/installed admission separately, recording package and device identity before writes.
- [ ] Implement checked request and backup policy, recovery extraction, full file transaction and first-boot completion verification without host ADB deployment.
- [ ] Test failure injection, receipt consistency, retry refusal and explicit recovery; retain old evidence.
- [ ] Build candidate from verified local application payload, inspect every UPG entry, run bounded native tool checks without activation.
- [ ] Commit after the above tests pass.

## Task 3: Chinese desktop firmware updater

Files: `installer/native/`, `tools/package_native_installer.py`, `tests/test_native_installer.py`.

- [ ] Test staging/request/result state machine, exclusive ownership and no activation replay.
- [ ] Implement Windows Chinese GUI with progress, explicit backup selection and actionable errors; no console or user-installed Python.
- [ ] Deferred by user: implement Mac equivalent and package separately; do not infer macOS support from a DMG extension.
- [ ] Validate UI and package locally; conduct real device update only after task 2 admission succeeds.
- [ ] Verify installed hashes, receipt, backups and reboot; document actual Win7/Mac test availability and remaining manual audio/UI checks.

## Execution ledger

- 2026-12-12: created isolated `cortex/native-firmware-installer` worktree from `afd4250`. Main AstraPod edits preserved.
- Baseline: stock bootstrap 4 tests passed. First UPG test invocation could not load an existing CFFI DLL under sandbox; retry with read permission, no dependency changes.
- Ruling: larger packages must opt into a larger format resource ceiling; do not silently relax the old default. Device extraction will use bounded files on internal storage, not a full-package RAM buffer.
- Task 1 complete: 5 payload tests and 14 UPG tests passed. Replay test exposed shell `set -e`/AND-list behavior; replaced compound admission lines with independent checks.
- Task 2 file engine: 5 tests passed, including per-write interruption rollback, corrupt backup refusal, unknown state refusal and explicit rollback. Git Bash fixture needs elevated filesystem access to create nested temporary directories; no device writes occurred.
- Current complete archive: 913 files, 555333152 uncompressed bytes, 270057216 gzip bytes, 33 chunks. SHA256 `e26a8beca5e06df09313e9dc96e83a1d0d256426fb3b81bcfc9dfb5caef41e77`. Actual applications use `afd4250`, not Folia.
- User scope update: **complete Windows first; Mac deferred**. No Mac implementation/release is required in this pass.
- Device read-only check: normal boot and idle PCM, update flag clear; internal storage has 881696 KiB available. Real full-package test must remain blocked until space admission passes; no transactions or music deleted.
- User chose **not to migrate music**. Continue development; do not delete/move music to make tests pass.
- Native Win32 Chinese GUI now builds and was opened locally. Check/backup/progress controls are visible, and the no-payload preview keeps installation disabled. This is not Win7 hardware verification.
- Important discovery: Zig's `x86-windows.win7-gnu` target still linked UCRT. Replaced CRT startup and formatting with explicit Win32 entry, Heap APIs and bounded concatenation. Both preview and full transport branches compile/self-test; PE audit admits only six system DLLs, no CLR/UCRT/delay imports. Pinned scsitool separately imports KERNEL32/MSVCRT.
- Milestone review found and fixed: partial copies blocking rollback; metadata not bound to executable UPG entries; repeated detection leaving Install disabled; truncated post-commit metadata blocking recovery; incomplete checksum coverage; interrupted receipt publication. Incomplete files are preserved as evidence, never cleared to continue.
- Current recovery route is **installed Remix only**, one target profile, with historical namespace fingerprinting, fixed-file backups, boot backup, explicit full/skip policy, bounded archive extraction, rollback-only reentry and normal-boot receipt. It is not a stock-first route or a general public installer.
- Normal-boot verification checks a changed boot session, Sony completion flags, read-only system mount, expected boot hash, original backups, exact complete file checksum inventory, and Sony player process. A host acknowledgement prevents forcing USB storage on subsequent boots; USB loss/timeouts remain inconclusive.
- Complete application archive candidate `payload-native-r1.tar.gz`: 915 files, 555455039 unpacked bytes, 270101555 compressed bytes, SHA256 `61a25b750170916decb2df46d6f06d147e7900496232c7156e5cda0009c51e19`. It predates the final backup-link check; rebuild before packaging. No second flashable EXE/UPG has been generated in this development pass.
- Remaining implementation gates: stock-first integration with pinned boot bootstrap and all replaced-file backups; previous native-package state reconciliation; explicit preservation/association of published prior UPG/request; full recovery userspace execution and real device round trip; Win7 SP1 x64 validation. Mac remains deferred.
- A broad `test_native*.py` invocation also matched the unrelated Linux EGL pacing test; that test could not start `cc` on Windows. Native installer tests are run explicitly rather than claiming that broader invocation passed.
- Final explicit host-only suite: **37 passed, 0 failures, 0 errors**, 336.14 seconds; source hashes stayed unchanged. Includes interrupted final/temporary host acknowledgements (0/partial/full bytes), with preserved evidence and no activation replay. Report: local `outputs/native-firmware-installer/host-verification-r2/`. No real recovery boot, Win7 machine test or device write.
