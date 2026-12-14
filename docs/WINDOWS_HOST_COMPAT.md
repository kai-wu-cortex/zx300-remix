# Remix 1.0 的 Windows 兼容性

请先核对[适用机型和必需记录](UNIFIED_WINDOWS.md)。即使电脑能打开安装器，仍须匹配 Sony 2.02 的 NW-ZX300A、一个受支持的安装来源和该机的完整记录。

1.0 的重装和升级都使用内置的 Win32 Python 3.8.10 和 Android Platform-Tools 30.0.5。无需另装 Python、配置 PATH 或手动输入 ADB 命令。详见[运行库来源和许可](../LICENSES/WINDOWS-RUNTIME.md)。

## 目标与证据

| Windows 桌面系统 | 主机目标 | 当前验证 |
| --- | --- | --- |
| 7 SP1 | Intel / AMD x86、x64 | 版本分支与静态检查，未在该系统运行 |
| 8、8.1 | Intel / AMD x86、x64 | 分别检查版本分支和清单，未在该系统运行 |
| 10 | Intel / AMD x86、x64 | 版本分支与静态检查，未在该系统运行 |
| 11 | Intel / AMD x64 | 0.5.8 曾在一台 NW-ZX300A 上接续完成重装。1.0 尚未进行实机写入验证 |

采用 Win32 x86、PE 子系统 6.1 和独立入口。64 位 Windows 需要可运行 32 位程序的环境，见 [Microsoft WOW64 说明](https://learn.microsoft.com/en-us/windows/win32/winprog64/running-32-bit-applications)。[应用程序清单](https://learn.microsoft.com/en-us/windows/win32/sbscs/application-manifests)分别声明 7、8、8.1 与 10/11 的兼容标识。未验证 ARM64。没有 Win7 SP1 的系统不会进入安装。

## 安装前

1. 在 Windows 设备管理器中确认 ADB 接口已正常识别。切换 USB 大容量存储后，电脑还需要能识别 WALKMAN 内部盘。仅能打开音乐文件夹并不能证明 ADB 驱动已就绪。
2. 在电脑本地核对 EXE 的 SHA-256。请使用支持文件权限控制的本地临时目录，确保系统可用管理员身份运行程序。缺失系统组件时请通过 Windows 正规维护渠道处理，勿从第三方网站单独下载 DLL。
3. 先关闭播放器的存储共享，保持 USB 调试，双击安装包。1.0 会自行检查主机与安装组件，不需要额外下载检测程序。请等到助手提示再开启大容量存储。

Sony 原版窗口、升级组件和配套 VC++ 2010 DLL 保持原字节。社区重打包的 EXE 未获 Sony 签名。如果程序无法启动，记录 Windows 版本、系统架构和完整报错，勿通过停用系统防护或改用历史安装包来继续。

## 开发验证

`tools/build_portable.py` 回读最终 EXE，并使用解包后的原生入口与内置 Python 自检。`tools/windows_compat.py` 单独生成的主机检测工具只检查原生环境，不能验证 ADB、驱动、设备或安装结果。

对解包后的 `RemixStart.exe` 可用 `--self-test` 测试模拟版本分支，用 `--host-check` 对当前电脑做静默检查。请勿将这些参数传给发布的外层 EXE。退出码 0 仅表示对应检查通过。80 表示系统版本不符合，81 表示架构不符合，82 表示 SHA-256 服务不可用，83 表示无法加载系统组件，84 表示系统接口缺失，85 表示临时卷不满足文件权限要求。

各版本完成验收需记录实际系统版本、构建哈希、中文路径启动、UAC、USB 识别、错误机型拒绝、未决事务续验、备份、Sony 窗口传输、普通启动回执和文件核验。主机检查通过不能替代这些记录。请勿把带设备身份的事务文件或备份提交到仓库。
