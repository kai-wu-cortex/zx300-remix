# v0.5.7 — Wampy 占用修复与统一安装包

> 历史文档：这里的旧安装入口不用于新的 Windows 发布。0.5.7 自制向导已作废为新安装入口；请使用 [Sony 原版窗口路线](UNIFIED_WINDOWS.md)，并核对实际包的适用设备和状态。保留本文用于旧事务核对及恢复。

PR #1 已合入 `main`，仓库主分支改为 `main`。本次发布 Windows x64 图形安装器、macOS Universal 图形安装器和高级 CLI 完整离线包，三者版本统一为 v0.5.7；应用核心仍为 v0.4.0。旧标签和旧 Release 附件保持不变。

修复安装、入口回退及卸载时，旧 Wampy 进程仍持有被替换的可执行文件，导致最后恢复 `/system` 只读返回 EBUSY 的问题。事务锁内先校验固定服务配置、服务状态及进程摘要，再请求正常停止并等待退出；停止失败、超时、未知进程或孤立进程时，在系统写入前中止。不按进程名批量强杀，不放宽机型、固件接口、备份和事务要求。

保留 v0.5.6 的 UTF-8 / LF 脚本写出与写入前失败事务续装。兼容识别已发布旧版 LF / CRLF 暂存脚本作为证据，实际只执行新版带检查的脚本。部分写入、暂存缺失或系统分区已可写的旧失败现场仍会停止，不能通过删除事务或重刷 Wampy 强行继续。Windows 用户使用新程序和原工作目录，点击“继续上次安装”；已经完整安装者无需为更新电脑安装器重新刷写播放器。

附件：

- `zx300-remix-windows-x64-0.5.7.zip`：内置 GUI、Python、ADB、备份/驱动工具、匹配 Wampy 文件及全部应用依赖。
- `zx300-remix-macos-universal-0.5.7.zip`：macOS 13+，Apple Silicon / Intel 通用 App，内置 Python / ADB。仍要求先完成 Wampy 引导并开启 root ADB；不宣称支持从原厂存储模式自动完成首次引导。
- `zx300-remix-tools-0.5.7.zip`：高级 CLI，包含完整离线依赖，主机仍需 Python / ADB。
- `SHA256SUMS`、`VALIDATION.json`：附件摘要、精确源码与 CI 对应关系、验证范围。

CI 覆盖完整安装器测试、模拟旧 Wampy 文件占用的真实 shell 事务、停止失败/超时/错误摘要、旧脚本兼容、Windows 包内运行时及离线校验、macOS 双架构构建/签名/搬移、CLI 解压后的断网准备。精确结果见 `VALIDATION.json`。本次没有对用户播放器执行安装、卸载或重启；通用修复的实机续装、干净原厂端到端安装及实际音频功能仍待验收，应用偶发重启和帧率限制未改变。

应用核心、运行库、Wampy 与重链接材料沿用 [v0.4.2 对应源码附件](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.4.2)，Windows 备份工具源码沿用 [v0.5.0 附件](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.0)；本次安装器源码由 v0.5.7 标签提供。

指南：[Windows](ONE_CLICK.md) · [Mac](MACOS.md) · [首次安装 / CLI](FIRST_INSTALL.md) · [Agent 安装指南](../Agent_Install_Gudie.md) · [修复比对](V056_FIX_INTEGRATION.md)。
