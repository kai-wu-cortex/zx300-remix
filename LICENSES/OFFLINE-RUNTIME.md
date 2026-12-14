# Offline payload attribution

## Remix 1.0 for Windows

The community installer packages the stock ZX300 bootstrap archive from
Wampy, Rockbox scsitool and application resources for the player. The
installer checks the original bootstrap and constructs the update locally
for the verified device. Sony's original update program and DLL are included
in an unsigned community package. See [Windows runtime notices](WINDOWS-RUNTIME.md)
for the embedded Python and ADB components.

- Wampy by unknown321 uses GPLv3 with the Commons Clause. See
  [WAMPY-LICENSE.txt](WAMPY-LICENSE.txt). Distribution here is free of charge.
  This does not grant commercial redistribution rights.
- Rockbox contributors provide scsitool under [GPLv2](GPL-2.0.txt).
- Ubuntu ARM libraries retain their individual licenses. See the package list
  in [runtime.lock.json](../installer/first_install/runtime.lock.json) and
  copyright notices bundled with the libraries. The installer does not execute
  Debian maintainer scripts or install these libraries on Windows.

Sony platform drivers remain on the user's compatible device. No private
backups, accounts, cookies, media or pairing secrets are included.

## Historical offline package

The earlier offline installer aggregated unmodified Wampy v1.14.1 installers
and uninstallers, Rockbox scsitool v27 and pinned Ubuntu ARM libraries.
Its `offline/manifest.json` recorded hashes and upstream provenance. The
v0.4.2 release included separate application source, relinking materials and
runtime source packages. That release and its attachments have been withdrawn.
For historical Mac runtime notices see [MACOS-RUNTIME.md](MACOS-RUNTIME.md).
