# v0.5.3 — 已有 Remix 卸载与原厂恢复向导

Windows 检测到已安装 Remix 后，新增 **卸载恢复原厂**：校验本机原始文件，备份 boot，归档应用、账号、缓存及旧安装记录，再运行内置匹配的 Wampy 卸载包。用户无需敲命令或另外下载依赖。

- 支持正式安装记录；早期开发版须有可校验的原始 Wampy 与 Sony 文件，缺失时停止。
- 归档中断可继续，已有归档不覆盖；固件升级触发前持久保存意图，USB 断开或超时不会自动重刷。
- 卸载后 ADB 可能关闭，支持同一设备的存储连接确认；明确区分 ADB 文件核验与用户确认。
- 恢复确认后可选择新的电脑工作目录重新首次安装，原备份和归档继续保留。
- 保留双 USB 模式识别、官方 2.02 手动确认、可选系统区域备份及已有 Remix 检查。

下载 `zx300-remix-windows-x64-0.5.3.zip`，完整解压后双击 `ZX300-Remix-Installer.exe`。

[安装指南](https://github.com/kai-wu-cortex/zx300-remix/blob/v0.5.3/docs/ONE_CLICK.md) · [卸载与原厂恢复](https://github.com/kai-wu-cortex/zx300-remix/blob/v0.5.3/docs/UNINSTALL.md)

此流程还原保存的 Sony 文件和启动配置，**不是整机分区镜像重刷或隐私擦除**。Walkman One 设备仍需对应 StockRevert。软件测试不等于刷写实测：本版未在真实播放器执行卸载或固件恢复，完整首次安装与恢复闭环仍待验证。

应用核心保持 v0.4.0，Mac / CLI 包保持 v0.4.2；[备份组件源码沿用 v0.5.0](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.0)。播放器现有的偶发重启等已知问题未在本次安装器更新中修复。
