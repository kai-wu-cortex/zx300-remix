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

- [ ] Test explicit larger container bounds while retaining existing default limits and all integrity checks.
- [ ] Implement deterministic validated archives and bounded UPG chunks, with sizes/hashes for every chunk and full archive.
- [ ] Test reconstruction, corruption, extra members, unsafe destinations and truncation; run the actual generated extraction script in isolated fixtures.
- [ ] Commit the tested component.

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
- [ ] Implement Mac equivalent and package separately; do not infer macOS support from a DMG extension.
- [ ] Validate UI and package locally; conduct real device update only after task 2 admission succeeds.
- [ ] Verify installed hashes, receipt, backups and reboot; document actual Win7/Mac test availability and remaining manual audio/UI checks.

## Execution ledger

- 2026-12-12: created isolated `cortex/native-firmware-installer` worktree from `afd4250`. Main AstraPod edits preserved.
- Baseline: stock bootstrap 4 tests passed. First UPG test invocation could not load an existing CFFI DLL under sandbox; retry with read permission, no dependency changes.
- Ruling: larger packages must opt into a larger format resource ceiling; do not silently relax the old default. Device extraction will use bounded files on internal storage, not a full-package RAM buffer.
