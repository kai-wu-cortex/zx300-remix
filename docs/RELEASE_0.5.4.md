# v0.5.4 — 官方 2.02 识别与 Windows 维护流程修正

修复用户安装日志中 Sony 2.02 被误判为未知固件的问题，并保留 v0.5.3 的卸载恢复向导。**`bc91510ff924d28288986289182dedc2` 已从 Sony 官方 2.02 固件中提取核实，并非仅凭用户报告加入白名单。** 新版同时核验其 SHA256，覆盖识别、首次引导、卸载原件及恢复确认。

下载 `zx300-remix-windows-x64-0.5.4.zip`，完整解压后双击 `ZX300-Remix-Installer.exe`。Python、ADB、Wampy、备份工具和运行依赖继续全部内置。

- **已有 Remix 直接进入维护界面**：按内置完整包清单只读核验全部 912 个组件，区分缺失、差异及断线未读完；不会再把检查结果当作首次安装成功。
- **可读检查报告**：增加“查看检查报告”，同时输出 TXT / JSON，列出固件、组件、原始 Wampy、空间、不同类型备份和入口回退条件。
- **独立回退预检**：同设备入口备份即使来自没有官方 GUI 事务的旧安装，也可进行预检；实际回退仍需用户选择。自定义 force/modifications 记录只保留，不自动执行、不转换事务、不沿用旧授权。
- **准确空间说明**：当前完整包首次安装需要 `/contents` > 1,700,856,412 字节、`/system` > 95,362,350 字节。维护检查不使用首次安装门槛，不会因为内部剩余 1.64 GiB 小于文档“约 2 GB”就直接拦截。
- **保留 v0.5.3 功能**：ADB 与存储双模式识别、选择跳过系统备份、卸载前数据归档、固定 Wampy 卸载包、不可重复的固件触发事务及恢复确认。

[安装说明](https://github.com/kai-wu-cortex/zx300-remix/blob/v0.5.4/docs/ONE_CLICK.md) · [Agent 指南](https://github.com/kai-wu-cortex/zx300-remix/blob/v0.5.4/Agent_Install_Gudie.md) · [官方固件核验链](https://github.com/kai-wu-cortex/zx300-remix/blob/v0.5.4/docs/SONY_202_PROVENANCE.md) · [卸载说明](https://github.com/kai-wu-cortex/zx300-remix/blob/v0.5.4/docs/UNINSTALL.md)

已有机器：选回原工作目录 → **检查已有 Remix** → 查看报告。912/912 一致且回退预检通过，可以保留现有安装进行人工功能验收；不必为了“首次安装完成”重刷。没有完整系统区域备份就如实标记，boot / 入口备份不能替代它。

本版为安装器修正，应用核心仍为 v0.4.0，Mac / CLI 发布包仍为 v0.4.2。软件测试、Windows 原生 GUI 与离线包验证记录在附件 `VALIDATION.json`。本轮没有对真实播放器刷写、卸载或重启；干净原厂首次刷写、Windows 实机驱动和系统备份恢复仍未实测。播放器的触控、实际声音、登录、联网、锁屏及偶发重启不属于本次已验证修复。
