# ZX300 Remix v0.4.2 — 完整离线安装

修复安装阶段依赖下载被重置（WinError 10054）导致中断的问题。Windows/macOS 安装包已内置主机 Python/ADB、完整应用及 ARM 运行库、Wampy v1.14.1 的 stock/Walkman One 安装和卸载文件、SCSI 工具。用户只需下载对应平台 ZIP 及 SHA256SUMS；不再分别下载 core、deb 或 Wampy。CLI tools 包也含完整设备依赖，但主机 Python/ADB 由 CLI 使用者自行提供；普通用户选平台包。

安装准备与校验只读本地文件，缺文件或损坏即停止，绝不回退到联网下载。更新的是安装器和分发方式，应用核心继续复用 v0.4.0，不改变播放器当前功能。

原厂 ZX300 无需 Walkman One：备份 → Wampy（stock / NW-ZX300）→ ADB → Remix。原厂 Wampy 的两次启动、开启 ADB 和备份仍有人工步骤。Mac 仍要求先完成 Wampy/ADB 引导。`Install-Walkman-One.cmd` 只供已经安装 Walkman One 的用户使用。

旧安装失败用户保留原 `zx300-setup`、日志和备份，完整解压新版后通过 `--work-dir` 选择原事务。不得删除事务来重复触发升级。平台包内包含完整依赖不代表包含个人原厂分区备份、Windows USB 内核驱动或另一台机器的 Sony 固件；没有更改驱动签名策略。

验证范围和附件哈希见同页 VALIDATION.json。离线测试禁止 HTTP、socket 和外部/USB 命令，从空下载缓存验证准备流程及重入。干净原厂整机首次刷写、不同 Windows 驱动环境仍未覆盖；偶发重启尚未宣称解决，60 FPS 不是全局保证，4.4 mm 尚缺耳机实听。Mac 为 ad-hoc 签名，未做 Developer ID 签名或 Apple 公证。
