# Sony 外壳安装器的 Windows 兼容性

本轮只涉及原生安装器、Sony 外壳后台助手和本机自检。已发布的 v0.5.7 通用向导仍使用独立的 Python 与 ADB 环境，适用范围没有变。不要将这里的助手与旧包混用。

[统一安装与升级 EXE](UNIFIED_WINDOWS.md) 另含两套首装运行库，Windows 7 SP1、8、8.1 和 32 位 Windows 10 可进入兼容分支。独立检测程序不检查 Python、ADB 或 USB 驱动。

## 目标与证据

| Windows 桌面系统 | 主机目标 | 当前验证 |
| --- | --- | --- |
| 7 SP1 | Intel / AMD x86、x64 | 版本分支与静态检查，未在该系统运行 |
| 8、8.1 | Intel / AMD x86、x64 | 分别检查版本分支和清单，未在该系统运行 |
| 10 | Intel / AMD x86、x64 | 版本分支与静态检查，未在该系统运行 |
| 11 | Intel / AMD x64 | 22631 本机主机检测、模拟事务和组件核对。本次构建尚未实刷 |

采用 Win32 x86、PE 子系统 6.1 和独立入口。64 位 Windows 需要可运行 32 位程序的环境，见 [Microsoft WOW64 说明](https://learn.microsoft.com/en-us/windows/win32/winprog64/running-32-bit-applications)。[应用程序清单](https://learn.microsoft.com/en-us/windows/win32/sbscs/application-manifests)分别声明 7、8、8.1 与 10/11 的兼容标识。未验证 ARM64。没有 Win7 SP1 的系统不会进入安装。

## 安装前

双击同批生成的 `ZX300-Remix-Windows-Check.exe`。该工具不要求管理员权限，不枚举 USB，不含 UPG，不创建安装事务。它检查 Windows 版本、CPU 架构、SHA-256 服务、临时目录所在卷的权限支持和安装组件的系统导出。缺失系统组件请通过 Windows 正规维护渠道处理，勿从第三方网站单独下载 DLL。安装器在保护安装目录和发送设备请求之前还会对实际解包目录重做检查。

Sony 原版窗口、升级组件和配套 VC++ 2010 DLL 保持原字节。重打包后的外壳是未签名的 Remix 开发包。设备仍须满足机型、固件接口、USB 标识、空间、备份策略和事务约束。已有 Remix 的绑定升级不能用于干净原厂首装。升级最终以普通启动后的 RXR1 回执为准，保留失败记录和备份。

## 开发验证

用 `tools/package_sony_windows.py` 的 `--preview`、`--sony-exe`、`--zig`、`--scsi` 和 `--out` 生成无固件预览和配套检测程序。提供受固定哈希保护的外壳及 USB 工具，生成时读取常规与延迟导入，最终 EXE 再次解包比对。检测程序单独放在输出目录，未加入 Sony CAB。单独构建 `tools/windows_compat.py` 只能做基础环境检查，没有来自整包的接口表。

可用 `--self-test` 测试模拟版本分支，用 `--host-check` 对当前电脑做静默检查。退出码 0 仅表示对应检查通过。80 表示系统版本不符合，81 表示架构不符合，82 表示 SHA-256 服务不可用，83 表示无法加载系统组件，84 表示系统接口缺失，85 表示临时卷不满足文件权限要求。

各版本完成验收需记录实际系统版本、构建哈希、中文路径启动、UAC、USB 识别、错误机型拒绝、未决事务续验、备份、Sony 窗口传输、普通启动回执和文件核验。主机检查通过不能替代这些记录。请勿把带设备身份的事务文件或备份提交到仓库。
