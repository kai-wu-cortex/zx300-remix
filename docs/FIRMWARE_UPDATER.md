# Remix EXE firmware updater: implementation status

## 2026-12-10 successor candidate (fw2.1)

The schema-2 successor was built with a NEW transaction id. The existing failed
transaction is retained byte-for-byte. Admission binds its exact file inventory,
all hashes, host journal and both sets of original-file backups; any engine
marker, unknown member, changed backup or additional firmware transaction blocks
normal host admission. This reconciliation is specific to failure BEFORE the
file engine. It is not a generic force/resume option. Before publication, the
host preserves a matching old root UPG in the successor's `superseded.UPG`, then
atomically publishes the new package. Foreign UPG bytes are rejected.

Recovery/normal tools remain separately bound. Missing required tool guards and
legacy schema 1 packages are rejected. The wrapper safely creates absent mount
points in the recovery ramdisk and logs its phase/exit code to `wrapper.log`
after identity and transaction admission. The recovery CPIO has no `/data`
directory; the corresponding creation is commented out in recovery init.rc.
The generated wrapper must not assume the normal-boot directory tree exists.

The first fw2 EXE smoke test caught an isolated-Python import error; fw2.1 fixes
the co-packaged reconciler import under `python -I`, covered by a regression.
Use `tools/package_firmware_exe.py` to package a new output path; it refuses to
overwrite an earlier EXE and excludes journals/backups/account data from inputs.

Fresh verification: 44 firmware regressions passed, including recovery BusyBox
transaction fixtures on the device. Three chroot fixtures with extracted
recovery bash/loader/libraries/BusyBox passed: commit, rejection of the old normal
BusyBox hash, rejection of a corrupt normal tool. Chroot mount/NVP/extraction
operations are test substitutes, with no real device nodes or bind mounts.
Separately, real normal AND recovery fwpchk accepted the exact candidate and
extracted all seven entries with matching hashes in normal boot. The packaged
fw2.1 EXE passed `--preflight` on the target. No activation or reboot was sent.
Full recovery boot, real remount/flag cleanup and power-loss behavior remain
unverified; this is a local candidate, NOT a validated release or successful flash.
The broad Python suite also reported unrelated-module errors and stalled during
final reporting; its log is retained. The firmware regression suite is green.

**Correction to older notes below:** the extracted recovery parent's first-script
failure branch unmounts contents, clears fup, logs FAIL and exits. The normal boot
copy has different behavior. The fixed update screen after the prior failure
must not be described as a proven automatic reboot loop. The BusyBox mismatch is
statically established, not a captured original recovery execution trace.

Local evidence and artifacts: `outputs/EXE实际刷写候选/fw2修复与验证.md`.

## 2026-12-10 update

**Reconnection finding:** the actual update failed at the first script. Existing
payload/boot hashes still match their originals, the new version file is absent,
and no file-engine transaction markers were created. The package incorrectly
used normal-boot tool hashes in the independent recovery ramdisk. Read-only
recovery extraction proves different BusyBox, fwpchk, NVP and update-script
hashes. The original artifact is retained as failed evidence, not a release.

The builder now requires schema 2 with separate recovery interface bindings,
including the exact recovery partition hash checked by normal host admission.
Normal utilities are checked under mounted `/system/bin` in recovery. Package
regressions and isolated wrapper tests pass; the extracted recovery BusyBox also
passes the file-engine fixtures in normal boot. These are not a complete
recovery-boot or power-loss test. No second package has been activated, and old
transactions remain preserved pending explicit reconciliation.

The following activation checkpoint predates that reconnection finding.

**Post-reset evidence (01:03 local): actual EXE update failed.** One owner-operated
reset restored the main UI and ADB. Read-only capture shows `/var/update.log`
passed MD5/signature validation and extraction, then reported FAIL immediately
after `EXEC FIRST SCRIPT`. Transaction state/result/events/engine.log and the
new updater version marker are absent. All four existing public files, bootimg,
Sony player, SoundService, platform plugin and update entry script retain their
pre-update hashes; `/system` is read-only. The four staged host-backup originals
also match. fup is idle (`0xFFFFFFFF`); fur remains E_FWUPSTART (`0x54525453`),
not completion. Evidence supports failure before the transaction engine's writes,
but does not identify the failed guard/command. No second activation, NVP write,
transaction deletion or rollback was performed. Do not release this candidate.
Local capture: `outputs/EXE实际刷写候选/recovered-readonly-20261210-010337/evidence.json`.

The paragraphs below retain the pre-reset checkpoint for context.

A target-bound existing-Remix reinstall EXE, recovery file transaction, host
coordinator and rollback command have now been implemented. The generated UPG
passed the target's native checker and all seven extracted entries matched.
An actual EXE run staged verified host/device file backups and sent one update
activation. At this checkpoint ADB has not returned and no device completion
receipt has been read: **actual flash completion remains unverified**. Preserve
the pending transaction and inspect it before any further activation.

The local evidence is under `outputs/EXE实际刷写候选/当前状态.md` in the parent
workspace. Tests cover the native file engine, isolated wrapper dispatch and
host resume logic; they do not establish real sudden-power-loss durability.
The artifact reinstalls four existing public files with identical bytes plus
an updater receipt. Clean-stock first installation is still unsupported.

The following sections are the **earlier container-only checkpoint**, retained
as historical evidence; their “no EXE” statements no longer describe the
current implementation.

---

Status on 2026-12-10: **candidate implemented, actual flash NOT verified;
device remains on the update screen. Do not release or repeat activation.**

The target-bound Windows EXE now contains a recovery wrapper, a fixed-file
transaction engine, mandatory verified host/device original-file backups,
resumable staging, a single activation journal and explicit rollback support.
It reinstalls four existing Remix files byte-for-byte and adds a version receipt;
it is not a clean-stock installer or Sony-signed firmware. Full system-region
backup was explicitly skipped by the user; original-file backups were verified.

Validation completed: 14 target BusyBox fixture transaction tests, 9 host tests,
4 isolated generated-wrapper execution tests and 3 package ownership tests.
Native fwpchk accepted the exact UPG and extracted all seven entries correctly.
The first EXE attempt stopped before activation because legacy ADB could not
open an absolute Unicode backup path. Relative filenames with Unicode working
directories fixed this, and the preserved preparing journal resumed normally.

Actual activation was sent once after both backup sets and staged package hashes
passed. No ADB/USB returned within 10 minutes; the user reported an unchanged
update bar near its beginning. No post-boot receipt has been obtained. Existing
transactions and all evidence remain intact; no second activation was sent.

Safety investigation found an admission gap: normal-runtime interfaces and boot
ramdisk checks do not establish the actual update ramdisk's interfaces. Early
guard failure before transaction ownership leaves fup unchanged; the stock
parent may reboot back into update. This is a hypothesis, not a confirmed root
cause. Fixed progress also cannot distinguish blocked I/O from rebooting. Native
fwpchk acceptance and isolated shell tests did not validate the full update
environment. No successful hardware flash or hardware rollback is claimed.

Local work transaction: `transaction-60d2965b35ca4f35/originals/0..3`.
Device stage: `/contents/ZX300-FW-60d2965b35ca4f35`.
UPG SHA256: `3c6880937242adf52a98f68fa8bce238589f25f7aa9a9fb302d1493bcfa27c34`.
EXE SHA256: `ceeeaf6ff4b313da404df979d9f4f0948c2928de9839a276e24ceae19ebec257`.
Do not delete these records or substitute another device's NVP/backup.

The remaining text records the earlier 2026-12-09 container-only milestone.
Its statements about missing implementation are historical; the failed/pending
real-device validation above supersedes them.

## Historical container-only milestone (2026-12-09)

The requested delivery is a custom Remix EXE using the Sony update workflow,
preserving stock Sony 2.02. It is not a Sony-signed Remix firmware. First install
and upgrades must have separate device-side admission and recovery logic.

## Completed container layer

`tools/sony_upg.py` implements the stock ZX300 v2 container format described in
Rockbox upgtools and the pinned nw-installer revision
`a032942e622f0d61b026e21c2379fcb618dcdbea`. It has no device operations, no firmware
activation, no release approval and no force/model override. The Python API
packs in memory; the CLI only inspects existing local files.

```powershell
python -m pip install -r tools/upg-requirements.txt
python -m unittest discover -s tests -p test_sony_upg.py -v
python tools/sony_upg.py <local-UPG-file>
```

Inspection checks bounded size/count, container checksum, stock-model signature,
reserved fields, entry alignment/order/bounds, trailing data, and byte-identical
repacking. It does not decompress entries or validate scripts/partition images.
`flash_ready` is always false; checksum and format validity cannot approve a
firmware transaction. Public format keys are not publisher authenticity checks.

Local Sony 2.02 reference: 117125312 bytes, 9 entries, SHA256
`a7be1b14505a50338caeb5c613a04aa93cdb2f219eb2b97f0243322ffb7d5a68`.
All decoded entries matched the earlier independent extraction; the entire
repacked UPG matched the original byte for byte. The firmware and extracted Sony
code remain local and are not added to source or distributed artifacts.

## Work required before producing a flashable EXE

1. Capture fresh device identity, active boot/update-script hashes, interfaces,
   installed payload hashes and all relevant transaction states. The previously
   recorded device was already running Remix; it is not a clean first-install
   target. Unresolved prior transactions must remain preserved and block writes.
2. Implement the dedicated recovery-context upgrade transaction. Existing Python
   first-install code assumes normal running services and ADB; it cannot be used
   unchanged in the firmware updater. Preserve accounts, pairing, caches and
   unrelated files. Validate exact before/after file manifests and free space.
3. Validate model/interface hashes before changing boot or owned system files.
   Full system-region backup may only be omitted via explicit recorded choice;
   replaced-file backups and verified restoration remain mandatory. A prior
   user's skip preference is not a default skip for other installations.
4. Verify durable transaction state, interrupted-write recovery, restoration
   verification, unmounts and update-flag handling in the actual update context.
   Never erase an earlier transaction or overwrite an unrelated pending UPG.
5. Build the UPG, validate it with the device's own `fwpchk` without activating
   the update, then package the Windows front end around that exact hash.
   Preserve the EXE's own confirmations and OS privilege prompts. Validate one
   activation and post-boot receipt on the target before claiming tested support.

The stock boot image's `install_update_script/icx_start_update.sh` validates and
extracts UPG entry 0 as `/update.sh`, entry 1 as `md5.txt`, then executes entry 0.
Its nonzero child-exit branch reboots without clearing `fup` in that branch.
Therefore a naive `set -e` preflight failure can leave the update flag active;
the custom transaction must explicitly handle a safe failure exit. The running
device's boot script may be modified by Wampy, so stock extraction alone cannot
establish live behavior. Handling the current firmware-update control flag is
distinct from deleting old Remix transaction evidence, which is prohibited.

The reference nw-installer script also removes `/opt2/workdir`, `/contents/steps`,
and the source UPG during its workflow. It is not a drop-in implementation of the
required transaction preservation. Sony update resources and any custom EXE
branding/distribution must be reviewed separately; a Sony signature on bundled
upstream code would not sign or endorse the modified payload.

## Historical format-only validation (2026-12-09)

After reconnection on 2026-12-09, the actual ZX300A (0x23000004) accepted a small
container built by this codec with its own `/bin/fwpchk -f <short-path> -c`.
Extraction of entry 0 matched the host-decoded padded bytes exactly. A damaged
payload was rejected; a damaged signature with a recomputed valid MD5 was also
rejected. These were inert test data, not an executable update. No update flag
was set, no payload ran, and no reboot was sent. `fup` remained `0xFFFFFFFF`,
`/system` remained read-only, and the owned `/tmp` test files were removed.

The native checker truncates long input paths (observed at 31 characters), so
host validation must use a short, newly reserved test path. A path-open failure
is not evidence that a valid container was rejected by the firmware format.
The active update script matches the official 2.02 extraction, SHA256
`2e7064202d6728b1a4ca2a086bc0b5c21dd768dc3b08a98f4ea85a7672a89810`.
Its child-failure reboot behavior described above therefore applies to this
device too and remains a release blocker for a naive update script.

Read-only reconciliation found the completed first-install receipt, valid
original wampy/appcfg checksums, and nine completed repair backup manifests
whose file hashes match their recorded originals. A planned rollback backup
does not yet exist because that rollback has never run. An earlier quality
attempt failed before system writes due to `/data` exhaustion; its incomplete
launcher backup is preserved and must never be treated as a rollback source.
The successful successor's backup was independently verified. No old record
was removed or reset. No UPG was present at the contents root; `/data` had
8024 KiB free at inspection, so large upgrade backups cannot assume that space
is sufficient. The explicit full-system backup skip does not waive file backups.

At this earlier checkpoint, no flashable Remix firmware EXE existed. Native
format acceptance alone did not validate recovery execution, bootstrapping,
upgrade or rollback. See the later stock-first checkpoint below. The Sony
session prototype has played completed
cache files through the native chain, but is still not the default streaming
backend and must not be advertised as included functionality.

## Stock-first device checkpoint (2026-12-10)

The device-bound `26384f288b464f6f` EXE has completed an actual stock-first
installation on one NW-ZX300A (`0x23000004`). The preceding restoration used the
unmodified official Sony 2.02 UPG; readback matched its entire system image and
stock boot prefix before the first-install EXE was started. Walkman One was not
used. This is a local experimental build, not a general release or a
Sony-signed Remix installer.

`installer/firmware/stock_host.py` coordinates a checked two-stage recovery
bootstrap and the existing complete first-install transaction. The package
binds physical model, device identity, normal/recovery interface hashes,
recovery partition and retained historical transaction inventory. It refuses
unreconciled old records rather than deleting them. `tools/stock_bootstrap.py`
constructs the checked derivative of the pinned upstream bootstrap, checks
userdata failures, verifies the generated boot image, and rejects replay of a
started second stage. The boot-only stage does not run optional peripheral
firmware updaters or use an empty-checksum erase fallback.

Both recovery stages completed on the real player. The generated boot image
matched the actual written boot prefix. Full installation deployed 913 public
components and reached `verified` after a new normal activation boot and
complete payload verification. ADB verification responses were interrupted
twice; the same unchanged EXE resumed from its persisted phase without
re-triggering either bootstrap or final activation. This was therefore a
successful resumable installation, not an uninterrupted one-click run.
Readback also observed a second post-activation boot identity without another
host reboot request. The prior kernel log records `fr_job` restarting the
system at approximately 69.57 seconds. Its trigger has not been established;
the interruption must not be explained as merely an ADB transport issue.
Payload acceptance passed, but startup stability remains an unresolved
release blocker despite the subsequent boot completing verification.

The user's explicit system-area backup skip was recorded. Mandatory original
boot and replaced-file backups were retained locally and on the device. The
prior installation's file archive, retirement mapping and all historical
firmware transactions remain evidence; none were reset to pass admission.
The owner subsequently authorized publishing this exact target-bound EXE as
an explicitly restricted prerelease; see
[Windows EXE Preview 1](releases/v0.5.6-windows-exe-preview.1.md).
This does not authorize publishing private device evidence or removing guards.

No real power-loss or rollback test was performed in this round. Successful
installation does not establish audio quality, login, Bluetooth, lock-screen
playback or native streaming support. A future update must bind the newly
installed base and account for all these retained transactions; neither an
old installed-Remix EXE nor this already-completed first-install transaction
may be replayed as a new upgrade.
