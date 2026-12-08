# Offline payload attribution

The offline installer aggregates unmodified upstream Wampy v1.14.1 installers
and uninstallers, Rockbox scsitool v27, and the exact Ubuntu ARM libraries pinned
in `installer/first_install/runtime.lock.json`. It does not execute Debian
maintainer scripts or install these libraries into the host operating system.
The complete payload preserves each extracted library's packaged copyright
notice. `offline/manifest.json` records hashes and upstream provenance.

Wampy: unknown321, GPLv3 with Commons Clause; see WAMPY-LICENSE.txt. Distribution
here is free of charge. This does not grant commercial redistribution rights.
Rockbox scsitool: Rockbox contributors, GPLv2; see GPL-2.0.txt.
Ubuntu packages retain their individual licenses, not a blanket project license.

Matching application source/relink material and runtime source packages are
provided as separate corresponding-source assets at the same GitHub release:
https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.4.2
Source assets are for rebuilding; users do not need them to install offline.
Host runtime notices remain in WINDOWS-RUNTIME.md and MACOS-RUNTIME.md.
Sony platform drivers remain on the user's compatible device. No private
backups, accounts, cookies, media or pairing secrets are included.
