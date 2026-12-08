# Windows 图形化安装向导

Windows 安装器 **v0.5.0**，应用核心仍为 v0.4.0。适用 Windows 10/11 x64（Intel / AMD）。原厂 ZX300 **不用先安装 Walkman One**，也不需要输入命令、安装 Python、ADB 或单独下载运行库。

## 开始安装

1. 从 [v0.5.0 Release](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.0) 下载 `zx300-remix-windows-x64-0.5.0.zip`，完整解压到电脑本地可写目录。不要在 ZIP 内运行，也不要只复制 EXE。
2. 双击 **`ZX300-Remix-Installer.exe`**，允许 Windows 管理员授权。GUI 未作商业代码签名；先核对下载来源与 Release 校验表。程序启动后会校验全部内置组件，缺失或损坏就停止，不会临时联网补下载。
3. 只连接一台 ZX300。未安装 Wampy 时开启 USB 大容量存储；已有 root ADB 时关闭大容量存储。播放器停止播放，保持供电，电脑工作目录预留至少 **5 GiB**（另需安装包解压空间），播放器内部至少约 2 GB。
4. 查看固件识别结果，选择保存备份和记录的工作目录，勾选界面的操作确认，点击 **“备份并安装 Remix”**。
5. 看到“进入备份模式”后，拔下 USB、正常关机，**按住播放键和音量－再插入 USB**。备份过程约需 20–40 分钟，实际以 USB 速度为准。读取结束后按提示正常开机，恢复此前 USB 模式，向导核对是否同一台播放器。
6. 备份校验通过后，向导准备 ADB 驱动、安装原厂对应 Wampy v1.14.1、在下一次启动自动开启 USB ADB，再备份入口并安装 Remix。等待升级的两次启动和最后一次激活重启；出现启动检查通过后，在播放器确认声音、触控和网络。

备份模式需要实体按键、系统可能需要确认 USB 驱动；这些动作不能由电脑软件代按。其余准备、文件复制、校验、ADB 开启、Remix 安装和恢复操作均在图形界面内完成。不要使用旧的 `Install-Walkman-One.cmd` 开始新的原厂安装。

## 原厂与 Walkman One 识别

- 有 ADB：校验实际启动参数中的 ZX300 型号、Sony 程序哈希和 Walkman One 标记。已有匹配 Wampy / root ADB 时跳过 Wampy 刷写。
- 只有 USB 存储：读取 SCSI 型号、序列号、固件版本和 CFW 标记。**2.02 版本号不能单独证明原厂**，界面会要求核对原厂状态；进入安装环境后仍核对原厂 Sony 程序哈希。
- 检测到 Walkman One 或 CFW 残留：禁用直接安装，点击“原厂恢复说明”。先保存备份，使用当前固件附带、与机型匹配的 `CFW/StockRevert` 按其说明恢复，再重新检测。按钮可打开该目录，不会自动执行未知恢复包。不要删除 CFW 标记骗过检测。
- 未知版本、伪装 WM1 型号、多个设备、已有 Remix：不强刷、不覆盖。已有 Remix 可做启动检查或用对应安装记录回退。

支持型号 ID：ZX300A `0x23000004`、ZX300 `0x23000006` / `0x23000007`；通过型号检查后仍须通过所有厂商接口哈希检查。

## 备份与回退

默认工作目录：`%LOCALAPPDATA%\ZX300 Remix\Installer`，可在界面修改。保留整个目录，尤其：

| 文件 / 目录 | 用途 |
| --- | --- |
| `system-backups/<时间>/system-region.bin` | WBRt 范围的系统恢复备份，2,885,156,864 字节 |
| `system-backups/<时间>/receipt.json`、`SHA256SUMS` | 设备标识、范围、长度和 SHA256；不是恢复实测证明 |
| `system-backup.json` | 当前备份凭据，安装前再次校验 |
| `bootstrap-backup` | Wampy 引导前 boot 镜像的电脑副本 |
| `remix-backup` | Remix 写入前的 Sony / Wampy 入口和事务 |
| `setup-state.json` / `windows-session.json` | 安装阶段记录，防止断线后重复触发刷写 |
| `logs`、`adb-driver.log` | 图形界面事件及驱动日志 |

系统区域备份**不包含完整音乐库**，音乐仍需另存。界面只调用 WBRt 底层的只读备份命令，不提供未经验证的整机镜像写回。绝不能把另一台播放器的系统备份刷入自己的机器。

- **仅备份系统**：不安装 Wampy 或 Remix；读取期间可取消，保留部分文件但不会标记为完成。
- **继续上次安装**：选择原工作目录，再点击此按钮。升级指令已发送或结果不确定时只等待设备，不重复刷写。旧 W1 事务不能改作原厂事务。
- **回退 Remix**：用同一台设备、原工作目录恢复安装前 Wampy / Sony 入口，保留账号及媒体缓存。完成后正常重启。它不等于卸载 Wampy或恢复整机原厂。
- **旧版下载失败**：不要删除旧事务；旧 W1 事务按[旧版恢复说明](WINDOWS_LEGACY.md)处理，新 GUI 会拒绝把它当作原厂安装继续。

如要完全卸载 Wampy，先回退 Remix，再使用包内固定版本、与基础固件对应的 Wampy uninstaller；详见 [首次安装与恢复](FIRST_INSTALL.md)。不需要 Walkman One 的原厂设备无需 StockRevert。

## 包内组件与验证边界

内置 Python、ADB、WBRt 备份组件、WinUSB 驱动生成组件、Rockbox SCSI 工具、Wampy 安装/卸载文件、完整 Remix 应用和 ARM 运行库。安装阶段没有 HTTP 下载路径。备份驱动只针对 `0E8D:2000`，ADB 驱动只针对 Sony `054C:0B8B`，不替换大容量存储或 USB DAC 驱动，不关闭驱动签名检查。来源见 [Windows 备份组件说明](../LICENSES/WINDOWS-BACKUP.md)。

自动测试覆盖固件识别、错机拒绝、备份校验、刷写阶段持久化、失败停止、包损坏拒绝、离线准备、中文路径以及 GUI 布局。**干净 Windows + 原厂 ZX300 的驱动和完整首次刷写仍待实机验证**；不能把软件测试通过说成所有设备一键安装已验证。Wampy 上游升级失败时不保证自动恢复整个 boot / 系统，因此保留原始备份和事务十分重要。

维护者构建：`python scripts/package_windows.py`。Windows 使用系统 .NET Framework 编译 GUI，构建机需 7-Zip；这些构建工具不需要用户安装。Mac 版维持 v0.4.2，见 [Mac 安装器](MACOS.md)；高级 CLI 路线见 [FIRST_INSTALL.md](FIRST_INSTALL.md)。
