# Windows backup and ADB driver components

The Windows GUI uses pinned components extracted, without modification, from
unknown321's WBRt v1.0.9. The build locks both the original EXE and every extracted
member in `installer/windows/backup.lock.json`. End users need no extractor.

- WBRt: https://github.com/unknown321/wbrt at
  `1841082c9ee674666fe548477f761bb97e830ea0`. See `WBRT.txt` (GPLv3 + Commons Clause).
- `wdi-simple.exe`: https://github.com/pbatard/libwdi at
  `30df0c0e051b0132c4b9ebed8c054bc8eb3aaaec`. See `LIBWDI.txt` and upstream driver notices.
  This generates device-specific WinUSB installation packages. It does not turn
  off Windows driver signature enforcement. Windows may show a driver trust prompt.
- `flash_tool.exe`: https://github.com/unknown321/mediatek_flash_tool/tree/v0.1.7,
  MIT; see `MEDIA_TEK_FLASH_TOOL.txt`.
- `DA.bin`: WBRt's unchanged download-agent binary, sourced by its Makefile from
  bkerler/mtkclient tag `1.9`, `mtkclient/Loader/MTK_AllInOne_DA_5.2136.bin`.
  This is a vendor binary, not authored or relicensed by ZX300 Remix.

Matching source archives are published with the Windows GUI release. The upstream
WBRt Makefile documents the compiler, WDK coinstaller, driver configuration and
loader origins. The GUI's backup command only reads the 2,885,156,864-byte system
region. It never invokes the flash tool's `-F` restoration option. A successful
read and hash check is not proof of tested disaster recovery or a complete media
backup. WBRt and Wampy retain their noncommercial restrictions.

The ADB driver targets only Sony `054C:0B8B` (ADB-only mode in Sony
`init.usbcfg.rc`); backup targets MediaTek `0E8D:2000`. Mass storage and USB DAC
interfaces are not rebound. Distributing the installer does not imply Microsoft
Authenticode signing or hardware certification of this GUI.
