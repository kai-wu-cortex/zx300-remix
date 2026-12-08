# v0.5.0 — Windows 图形化首次安装

本版更新 Windows 安装器，应用核心保持 v0.4.0；Mac / CLI 完整包仍使用 v0.4.2。

- 新增原生 Windows GUI，无须终端命令；内置 Python、ADB、备份 / 驱动组件、Wampy、应用和 ARM 运行库。
- 检测原厂、Walkman One、匹配 Wampy / ADB、已有 Remix 和未知状态。W1 提示先用匹配 StockRevert 恢复原厂；不能通过勾选确认覆盖这个拦截。
- 整合只读系统区域备份、设备身份与 SHA256 校验、原厂 Wampy 引导、自动开启 USB ADB、Remix 安装、一次激活重启和启动检查。
- 保留日志和事务；重复启动不重复触发不确定的升级，提供继续安装、启动检查和回退 Remix。
- 更新 Windows / Agent 安装指南，保留旧 W1 事务的恢复说明。

完整解压 Windows ZIP 后双击 `ZX300-Remix-Installer.exe`。需要用户允许系统授权，并按提示用实体键进入备份模式。系统备份为 2,885,156,864 字节，不包含完整音乐库；向导不执行整机镜像写回。详细流程见 [ONE_CLICK.md](ONE_CLICK.md)。

本版是正式软件 Release，不等于所有机型的刷写认证。**干净 Windows + 原厂 ZX300 的完整首次安装、驱动和故障恢复仍待实机验证。** 自动化验证范围以附件 VALIDATION.json 为准。此前偶发 Sony 重启、蓝牙吞吐及 60 FPS 限制仍然存在，本版不修改设备端应用。

应用及运行库的对应源码与重链接对象沿用 [v0.4.2 源码附件](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.4.2)。本版安装器源码见此标签；新增备份组件的固定源码和构建说明随 `zx300-remix-backup-sources-0.5.0.tar.gz` 提供。许可证见 LICENSES。
