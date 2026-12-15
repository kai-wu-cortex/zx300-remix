# macOS 图形化安装器

> **历史资料，仅供核对已有安装与事务。** 当前安装与更新请从远程 `main` 获取源码，遵循 [AI 调用规则](../AGENTS.md)和[源码安装指南](../Agent_Install_Gudie.md)。请勿按下文启动旧版安装或下载历史 Remix 包。

版本：0.5.7（复用 v0.4.0 核心包），SwiftUI 原生 App，macOS 13 或更新，通用二进制支持 Apple Silicon / Intel。App 内置 Python 3.14.10 和 ADB 37.0.3，无需 Homebrew、Python、Android SDK 或命令行配置。完整应用、ARM 运行库与 Wampy 配套文件均已内置，安装准备不需要联网。

## 支持边界：请先读这一段

**当前 Mac 版要求播放器已安装匹配的 Wampy v1.14.1 并开启 root USB ADB。原厂系统安装 Wampy 即可，无需 Walkman One。无论原厂还是 Walkman One，只有大容量存储可见、没有 Wampy/ADB 的机器，都不能直接由本 App 完成首次引导。**

[Wampy 上游安装说明](https://github.com/unknown321/wampy/blob/master/INSTALL.md)没有原生 Mac 安装器；[Rockbox rbscsi](https://github.com/Rockbox/rockbox/blob/master/utils/scsi/rbscsi.c)只有 Windows/Linux 后端。复制 UPG 不等于触发升级。本 App 不安装内核扩展、不关闭 SIP、不把不支持的 USB 引导显示为成功。

还没有 Wampy/ADB：先按[原厂安装说明](FIRST_INSTALL.md)在 Windows/Linux 安装 stock / NW-ZX300 对应的 Wampy 并开启 ADB，然后回到 Mac。本版完成后续 Remix 安装、双份入口备份、重启检查和回退，不是 Sony 签名整机固件。

## 使用

1. 下载 Release 的 `zx300-remix-macos-universal-0.5.7.zip` 并解压，将 **ZX300 Remix Installer.app** 放入“应用程序”或自己的可写目录。
2. 打开 App。连接播放器，暂停音频、开启 ADB 并关闭大容量存储，然后点“检查设备”。多台 ADB 设备、错误机型、固件接口不匹配都会停止。
3. 选择已经保存的原厂备份文件夹。程序只能检查目录非空，不能证明原厂分区备份完整或一定可恢复。
4. 选择工作目录，或保留默认的 `~/Library/Application Support/ZX300 Remix/Installer`。“准备安装包”从 App 内复制并校验完整离线包；安装时也会自动准备。
5. 检查通过后，“安装 Remix”才可点击。确认后自动备份、安装、正常重启并验证启动服务。写入时不要断线或强制退出。
6. 完成后在播放器上人工确认触控、声音、网络与视频。启动标记检查不等于所有功能实测通过。

已安装 Remix 的设备不会被首次安装覆盖，可在“备份与恢复”中验证运行状态。不会自动操作正在使用的播放器：检查/安装/重启都由界面按钮触发。

## 日志、断线与回退

工作目录包含 `mac-session.json`、`remix-backup`、`downloads` 和 `logs`。这是私有数据，不要整目录上传。安装不会写 App 包自身，因此可以从应用程序目录运行。

- 旧版下载中断：安装新版 App 后选回原工作目录，保留日志、备份及会话记录。新版只读内置文件，不会继续下载依赖。
- 写入中断：记录保留为 installing；不会当成新安装再次执行。请检查备份并使用恢复入口；若备份尚未生成，请保留日志排查。
- 重启指令返回不确定：记录先保存为 activation-requested，重新连接后点“继续启动检查”，只检查，不重复发重启。
- 回退：选择原来的工作目录，检查同一台设备，再点“检查备份并恢复”。程序同时校验机上与电脑备份、恢复 Sony/Wampy 入口并重启。账号和媒体缓存保留。
- 回退不是恢复出厂固件；完全回原厂仍需匹配的 Wampy 卸载；只有此前安装过 Walkman One 才需要其 StockRevert。恢复写入中断不会自动重试。

## 分发与验证状态

本版使用 ad-hoc 代码签名，用于校验包完整性；**没有 Developer ID 签名和 Apple 公证**，首次下载打开可能被 Gatekeeper 拦截。不要关闭 SIP 或全局 Gatekeeper。企业受管 Mac 可能需要管理员允许此应用。

自动化测试覆盖无 ADB/多设备拒绝、缺少备份与确认拒绝、同目录互斥、错误设备恢复拒绝、事务写入顺序和不重复重启。构建过程执行内置 Python 的导入、SSL/LZMA 与 ADB version 自检，不发送 USB 指令。Apple Silicon / Intel 的界面与实机刷写结果以 Release 的 VALIDATION.json 为准，不能把模拟测试描述成新设备完整实测。

开发者通过 `./script/build_and_run.sh` 构建并运行，`--preview` 打开不接触设备的界面预览，`--verify` 检查启动进程。`python3 scripts/package_macos.py` 生成通用 App 和 ZIP。运行库锁定见 `installer/macos/runtime.lock.json`。

本版安装包缓存按核心 SHA256 独立保存并重新校验，避免复用旧的完整安装包；旧包保留供旧安装记录恢复。已安装 Remix 的设备仍不会被首次安装流程覆盖。

## v0.5.7 更新

与 Windows / CLI 同步纳入 PR #1 的 Wampy 服务停止检查，安装与回退在替换系统文件前等待旧进程退出，避免恢复只读时 EBUSY。离线依赖和原始备份要求不变。Mac 界面仍要求 Wampy / root ADB 已就绪，既有中断事务保护不放宽；不把 Windows 自动引导或续装界面当作 Mac 已支持的功能。
