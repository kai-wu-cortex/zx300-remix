# Windows 统一安装与升级 EXE

当前正准备 0.5.8 Sony 窗口预发布版，须经本机 EXE 确认后发布。每个包仍绑定一台 NW-ZX300A 和经过验证的来源状态，重打包后没有 Sony 数字签名。旧 0.5.7 自制向导已停止作为新安装、升级和发布入口；0.5.6 控制台 Preview 1 也不是本路线。历史包与事务保留用于核对和恢复。

## 操作流程

1. 确认包适用于本机，核对发布者提供的 SHA-256。只连接目标播放器，停止播放并开启 USB 存储。
2. 双击 EXE，允许提权。后台助手检查主机、机型、设备标识、包内容和已知事务。在 Sony 窗口核对目标版本和备份说明，不同意请取消。
3. 按原版窗口提示更新。窗口关闭后保持 USB 连接，等待普通系统启动及核验。首装还会运行内置 ADB，可能需要 Windows 的 USB 驱动。不要手动再执行一遍升级。
4. 中断后保留原电脑、本地目录、播放器事务和备份。用同一包继续原事务。已经记录启动意图时不会自动再发同一条更新命令。找不到匹配记录、回执不完整或存在冲突时停止，先核对日志。

| 识别结果 | 处理 |
| --- | --- |
| 没有已装标记，且包含匹配的原厂路线 | 通过 Sony 窗口传输引导包，在 recovery 核对原厂接口并按策略备份。随后用 Wampy 原厂引导和内置 ADB 安装完整内容，保留 Sony 系统 |
| 旧版 Remix，历史与包内来源一致 | 执行绑定升级，检查原文件，按事务替换目标文件 |
| 同版本且有专门的修复包 | 走新的修复事务，仍要核对预期原文件。双击一份已经完成的旧包不会强制重装 |
| 新于目标、未知版本、历史冲突、机型或哈希不符 | 拒绝。不要删除事务、改版本号或用原厂首装包覆盖 |

版本按三段十进制数比较。没有对应来源的升级路线时须重新准备包。数据盘上的版本字符串不能单独证明来源。只按公开文件清单更新，不格式化，不迁移曲库、账号或蓝牙配对数据。

## Windows 兼容范围

| Intel / AMD 桌面系统 | 首装运行库 |
| --- | --- |
| Windows 7 SP1、8、8.1 的 x86 与 x64，Windows 10 x86 | 内置 Win32 Python 3.8.10 和平台工具 30.0.5 |
| Windows 10、11 x64 | 内置 x64 Python 和新版 ADB |

已有 Remix 的原生升级和修复无需首装运行库。首装前实际运行所选解释器、检查载荷并执行 `adb version`。组件缺失或启动失败时停止。运行库只随包解压，不加入系统 PATH。旧系统可能还需补齐 Windows 更新、运行库和设备驱动。独立的 [Windows 主机检测](WINDOWS_HOST_COMPAT.md) 只检查原生组件。

当前在 Windows 11 x64 做过分支模拟、包解出核对及两套首装运行库的离线测试。Windows 7 SP1、8、8.1、10 及真正的 32 位系统仍缺实机验证。仍需对各系统分别测试 UAC、USB 驱动、中文路径、窗口传输、备份、断线恢复和普通启动回执。

## 备份与确认

- 默认完整备份。只有显式选择 `--skip-system-backup` 的构建才会跳过系统区域，界面说明和事务保留该选择。boot 和被替换文件备份仍须通过校验。
- 首装主机记录位于 `%LOCALAPPDATA%\ZX300-Remix\unified-<USB 摘要前 16 位>\<事务 ID>\`，含 `journal.json`、`bootstrap-backup` 和 `remix-backup`。播放器首装系统镜像在 `/contents/ZX300-FIRST-<事务 ID>/system-before.img`。启动身份变化、文件和回执验证通过后才进入 `verified`。
- 原生升级可把根目录中完全匹配已核验前驱摘要的旧 UPG 归档到当前 RemixDev 目录后交接给 Sony。未知文件、归档冲突和未决事务仍拒绝，不删除前驱来通过准入。
- 原生升级的主机记录位于 `%LOCALAPPDATA%\ZX300-Remix\<事务 ID>\`。设备保留 `/contents/RX<事务 ID>/`，核对 RXR1、请求、提交状态和确认文件。连续升级时保留上次的完整私有记录。Sony 窗口退出和 USB 断开都不能证明安装成功。
- 遇到失败时保留所有原件及日志。该入口没有通用降级或强制回滚按钮。需要按对应安装事务核验原件后再单独恢复。

## 本机构建

使用 Windows 开发环境、Python 3.12、Zig、makecab、expand 和仓库的 UPG 依赖。不要提交私有清单、原厂镜像、运行库、设备备份或实机事务。

```powershell
python tools/unified_windows.py --catalogue local.json --sony-exe NW-ZX300_V2_02.exe --zig zig.exe --scsi scsitool.exe --out new-output
```

- JSON 顶层含 `target`、`device_sha256`、`usb_serial_sha256`、非空 `native` 数组和可选 `stock`。所有路径相对构建工作目录或使用绝对路径。每条路线用独立的 16 位小写十六进制事务 ID。
- `native` 的每项有指向已验证 UPG 目录的 `package`。连续升级先用 `tools/remix_release.py` 的 `prior_from_verified` 从旧包、RX 和私有记录快照生成 `profile.release`，再构建新 UPG。更早保留的 RX 用 `older` 按事务 ID 提供 `request` 和 `receipt` 文件摘要。旧首装过渡路线提供 `from`、`first` 和 `bootstrap`，后两项为旧首装 ID 和引导包 SHA-256。
- `stock` 需要 `id`、`full`、`full_sha256`、`original`、`recovery`、`stock`、`retained_history`、`runtime_root` 和 `compat_archives`。分别传入完整载荷、固定来源的原厂 Wampy 引导 UPG、两套接口摘要、已核验的旧记录清单和两个运行库目录。现代运行库需带受校验的 `runtime-manifest.json`。兼容目录放置 [Python 3.8.10 x86 嵌入包](https://www.python.org/ftp/python/3.8.10/python-3.8.10-embed-win32.zip) 与 [Android 平台工具 30.0.5](https://dl.google.com/android/repository/platform-tools_r30.0.5-windows.zip)，构建器固定两个文件的 SHA-256。
- 所有路线必须绑定同一设备、相同目标及逐文件相同的公开内容。构建器重新解包核对，输出 EXE 和 `assembly.json`，不会访问播放器。报告中的 `release_ready=false` 表示仍需完成发布验收。
