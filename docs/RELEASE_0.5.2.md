# v0.5.2 — 双 USB 模式识别与已有 Remix 检查

修复 Windows 安装器在 ADB 与大容量存储同时可见时直接停止的问题。通过已核实的 ZX300 ADB 读取机型和系统，不猜测电脑存储卷归属，也不通过该卷写入。

- 正式版与早期开发版 Remix 都能被识别，主按钮切换为“检查已有 Remix”，无需重新确认原厂或重刷 Wampy。
- 已有安装检查为只读，立即生成报告；早期开发版不再等待不存在的正式安装回执。
- ADB 不可用时允许检测已核实的存储设备，忽略未通过 ZX300 校验的其他 MUSIC 卷。
- 实际 ADB 安装 / 回退前检查存储共享和挂载，要求关闭大容量存储后再写入；ADB 可保持开启。
- 保留 v0.5.1 的手动确认官方 2.02、可选系统区域备份和全部离线依赖。

下载 Windows ZIP，完整解压后双击 `ZX300-Remix-Installer.exe`。已有安装请选择原工作目录，保留备份和事务。

[安装指南](https://github.com/kai-wu-cortex/zx300-remix/blob/v0.5.2/docs/ONE_CLICK.md) · [修复队列](https://github.com/kai-wu-cortex/zx300-remix/blob/v0.5.2/docs/INSTALLER_REPAIR_QUEUE.md)

当前已有安装可检查、继续原事务或按原备份回退；**尚不支持通用全组件覆盖重装**。本轮无可用实机 ADB，双模式设备实测与干净原厂首次安装仍待验证。应用核心保持 v0.4.0，Mac / CLI 已发布包保持 v0.4.2；[备份组件源码沿用 v0.5.0](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.0)。
