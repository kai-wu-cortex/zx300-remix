# Official Sony EXE Shell Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement and verify each task in this chat.

**Goal:** Reuse the original Sony self-extractor, SoftwareUpdateTool.exe and WmFwUpdater.dll for Remix, with no replacement installer UI.

**Architecture:** Locally verify and extract the pinned Sony 2.02 EXE, rebuild its CAB/configuration, and reconstruct its original self-extractor format. Keep original updater binaries byte-identical. Treat the outer package as unsigned Remix. A package requiring the separate native host request cannot silently be embedded as an official-updater-compatible firmware.

**Tech Stack:** Python build tooling, Windows makecab/expand, original x86 Sony components. No Python dependency on the end user's machine.

**Spec:** `docs/OFFICIAL_STYLE_INSTALLER.md`; user explicitly selected complete reuse of the official EXE shell on 2026-12-12. This supersedes use of the new Win32 frontend as the final installer UI.

## Global Constraints

- Windows first; Windows 7 SP1 x64 remains an actual-machine validation requirement.
- Preserve model, interface hashes, old transactions, backup policy and normal-boot completion checks.
- Do not claim Sony signing for a modified distribution.
- No production firmware or private device state uploaded to external services.
- Do not launch any flash-capable updater during shell-only verification.

## Review Focus

- Mutated official reference, unexpected CAB members, path traversal and oversized SFX tables must be rejected.
- Original component bytes must survive both CAB and SFX round trips unchanged.
- Original product versions cannot be raised to bypass update admission.
- A missing Remix request/backup policy/verified completion path must block a flashable build.
- Preview must contain no firmware payload; device disconnect/official exit is not Remix success.

## Tasks

1. Add failing parser/repack tests in `tests/test_sony_exe_shell.py`; implement bounded SFX codec in `tools/sony_exe_shell.py`. Verify original signature removal without altering executable sections.
2. Add local official-shell bundle builder `tools/package_sony_windows.py`: pinned component checks, original Windows CAB format, unchanged Chinese UI resources, preview route without UPG, fail-closed production route checks.
3. Build a local preview, re-extract through Windows tools, compare all member hashes and test original launcher startup without any firmware present. Record observed capabilities and remaining official transport integration blockers.
4. Inspect official version/firmware completion behavior before implementing its device-side request handshake. Do not publish a package if this integration is unverified.

## Ledger

- Current native UPG requires a separately created `ZX300-Remix.request` and a host confirmation. Official updater XML only describes firmware path/version/device entries. A file substitution alone does not satisfy that protocol.
- Sony original GUI and DLL have Chinese resources and native x86 code. No runtime dependency on Python/.NET is needed for their UI.
- Source binaries stay local. Changes in the original native installer and its reduced-space transaction engine are preserved.
- User approved a headless local verification helper, with the entire visible installer remaining Sony's UI. Implement a helper that prepares RX1 and observes RXR1; Sony alone owns transfer/activation. Do not patch or proxy the Sony DLL. Require connected USB storage before the helper launches the official UI, and preserve a launch-intent journal so retries cannot re-open the activation path automatically.

## Implementation result

- Original SFX codec, CAB builder and headless RX1/RXR1 bridge implemented. Candidate binds only the inspected existing-Remix ZX300A; stock-first is rejected.
- Read-only device inventory checked 915 files. Delta writes 3 files and reuses 912, with 110 MiB explicit-skip / 910 MiB full backup budget. No device writes or activation.
- Final review found premature file/lock release while Sony remained alive and a payload copy TOCTOU gap. Both fixed and regression-tested.
- 12 focused host tests passed. Final artifact and independent extraction report: local `outputs/official-shell-candidate-d6266f6f271a4560/official-reviewed/`. Previous candidate retained as superseded evidence.
- Preview process startup observed, but no targetable original GUI; no claim of visual validation. Candidate is not release-ready: real Sony transport, same-version admission, file-sharing compatibility, normal-boot RXR1, stock-first and Win7 remain unverified. No actual candidate launched or published.
