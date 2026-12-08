# Sony ZX300 2.02 主程序识别依据

核验日期：2026-12-08（北京时间）。适用于 Windows 安装器 v0.5.4。

## 修正结论

用户日志中的 `HgrmMediaPlayerApp` MD5 `bc91510ff924d28288986289182dedc2` 来自 Sony 官方 ZX300 2.02 包。v0.5.2 / v0.5.3 只接受旧的 `609961…` 及其 Wampy CUE 补丁版本 `f96c52…`，漏掉了这份官方程序。不能再仅凭这个 MD5 报告“未知修改固件”。

v0.5.4 对这份新增程序同时核验 **MD5 和 SHA256**，共享于 ADB 识别、卸载原始文件检查及恢复后的 ADB 确认；recovery 首次引导也有相同双哈希检查。机型、厂商接口、蓝牙固件、Wampy 原件、事务和备份检查继续保留。文件匹配说明这个主程序与官方原件一致，不证明整个系统分区从未改动。

## 可复核来源

- [Sony 中国 ZX300 2.02 支持页](https://service.sony.com.cn/download/firm/00002817.html)
- [Sony 国际 ZX300 2.02 支持页](https://www.sony.com/electronics/support/downloads/00016328)
- [Sony 官方 Windows 固件](https://walkman.update.sony.net/fw/pc/ZX300/NW-ZX300_V2_02.exe)
- [Sony 官方 Mac 固件](https://walkman.update.sony.net/fw/pc/ZX300/NW-ZX300_V2_02.dmg)

| 对象 | 字节数 | SHA256 |
| --- | ---: | --- |
| 官方 EXE | 119173704 | `c8a533db5d3638407e93446f5702f2e1b641db05dd68790a76d2a05aa16a1c66` |
| 官方 DMG | 119340186 | `7704f294eb7e9532259e4f21c8bde9640913911ad938280d393f73361dfffa89` |
| DMG 内 `NW-ZX300_V2_02/.Data/Device/NW_WM_FW.UPG` | 117125312 | `a7be1b14505a50338caeb5c613a04aa93cdb2f219eb2b97f0243322ffb7d5a68` |
| `system.img` 内 `/vendor/sony/bin/HgrmMediaPlayerApp` | 9055736 | `b3809b0ed65abe9060fa9f661eeae3b8460efca1bd108427b9aec32a64d5f0a4` |

复核步骤：从官方域名读取 EXE 并校验本地副本；下载 DMG，提取 UPG；使用 Rockbox `nwztools/upgtools/upgtool` 的 `nw-zx300` 模型解包。按长度前缀的 zlib 块还原 `6.bin` 中的系统镜像，并与固件 `1.bin` 清单对比：大小 838860800，MD5 `d147aabde49e1b4de3dc34ff0c54d3cb`。通过只读 `debugfs dump` 提取上述 ELF，计算 MD5 与 SHA256。该文件与本地 StockRevert 参考原件逐字节一致，差异字节数为 0。

仓库只记录核验方法与摘要，不重新分发 Sony 固件或提取的主程序。上述官方包仅用于开发端核验，安装器不要求用户另外下载它们。

## Wampy 的兼容边界

固定 Wampy v1.14.1 的安装脚本会先保存 `HgrmMediaPlayerApp_vendor`，再按旧 MD5 集合选择是否修改 CUE 图标。对 `bc91510…` 没有匹配分支，因此保留主程序原件；日志中的 `unexpected HgrmMediaPlayerApp hash` 是该可选补丁未应用，不等于整个 Wampy 安装失败。本版没有猜测补丁偏移，也没有把旧补丁哈希用于这份 ELF。

实际引导后仍必须检查固定 Wampy 二进制及接口哈希。此源码/固件核验不能替代干净原厂机器上的 Windows 首次刷写与卸载恢复实测。
