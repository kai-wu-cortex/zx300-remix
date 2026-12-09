# Firmware upgrade implementation plan

**Goal:** Build and exercise a standalone Windows EXE that reinstalls the current verified Remix payload through Sony's UPG boot update entry.

**Architecture:** Generated immutable shell transaction, fixed file ownership and hashes, file backups on contents plus host copy. An interrupted write re-enters the same UPG and restores originals before reporting failure. Windows Python coordinator packaged with its runtime in a C# self-extracting EXE performs admission, staging, activation once, and post-boot verification. No boot/kernel/library patch and no dependency on Walkman One.

**Tech stack:** Python standard library, existing sony_upg/cryptography builder, original BusyBox shell, .NET Framework C# wrapper.

**Scope ruling:** User authorized implementation and actual testing. Current device already has Remix, so this first target-bound artifact supports upgrade/reinstall only. Fresh-stock first installation is rejected, not advertised. It reinstalls the four verified public program files and adds an updater version receipt. Completed-cache Sony-session diagnostics are not a default streaming backend in this artifact.

**Constraints:** Preserve Sony 2.02, accounts, pairing, caches and old transactions. Bind model, device hash, firmware interfaces, current files and historical transaction evidence. Explicit system-region skip remains recorded; replaced-file backups are mandatory and hash-verified. Never permit arbitrary payload destinations, force mode, old transaction deletion, or unchecked boot/NVP writes. Firmware activation is only sent after staging and final admission. Preserve existing UPG conflicts. No network upload.

## Tasks

- [ ] Implement transaction generator and tests first: normal commit, corrupted staging/backup rejection, interruption before/after each rename and during rollback, idempotent terminal readback, unknown state/file refusal. Test generated engine in a new owned /tmp directory using target BusyBox; never map tests onto /system.
- [ ] Implement recovery wrapper: verify root/model/device/history/interfaces, mount system/data as necessary, extract fixed UPG entries with bounded short paths, backup before any system writes, restore read-only/unmount state, clear current update flag on controlled failure to prevent reboot loops. Physical sudden-power-loss durability cannot be guaranteed by SIGKILL tests.
- [ ] Implement host coordinator: package hashes, ADB identity, battery/MSC/PCM/status gates, host originals, persistent host journal, device stage/backup receipt, single activation, post-boot hashes and result. Repeated apply must inspect existing transaction rather than reset it.
- [ ] Build standalone EXE with embedded Python/ADB and bundle, source manifest and hashes. Verify extraction, preflight, refusal cases, then actual authorized apply and post-boot verification. Preserve evidence even if USB interrupts.
- [ ] Review generated script and host boundaries, document tested scope, backup/rollback, unresolved limitations.

## Review focus

FAT contents persistence versus system ext4; no reliance on rename alone without sync. Unknown files at transaction/temp paths must fail closed. Current package may be reinstalling identical bytes: report this truthfully. A completed marker alone never authorizes another package. Crash during rollback must safely repeat. ADB disconnection after reboot is not permission to trigger a second update.
