# Remix 1.1.1 · Windows 首装、升级与重装

**预发布风险**　早期 1.1 包有更新停滞报告，1.1.1 尚未验证能消除该风险。建议日常设备暂缓刷写。若播放器仍在更新，请保持连接，按[只读检查说明](UPDATE_STALLED.md)核对上次安装。

**只适用于 Sony 2.02 的 NW-ZX300A。** 先核对机身型号和播放器系统信息。标准 NW-ZX300（包括 64 GB 版）、Walkman One、已装 0.5.7 和来源不明的固件不在本版支持范围内。**1.1.1 尚未经真机刷写验证**，请先阅读[原厂首装及异常处理](FACTORY_WINDOWS.md)。

## 1. 下载并检查安装包

在 [GitHub Release v1.1](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v1.1) 的附件中下载 `ZX300-Remix-1.1.1-Sony-Windows.exe` 和同批 `SHA256SUMS.txt`。在存放这两个文件的文件夹打开 PowerShell，运行以下命令。

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\ZX300-Remix-1.1.1-Sony-Windows.exe' | Select-Object -ExpandProperty Hash
Get-Content -LiteralPath '.\SHA256SUMS.txt'
```

核对同名 EXE 的 64 个十六进制字符，忽略大小写。任何一位不符都请停止。社区安装器带有 Sony 原版更新组件、Python 和 ADB，外层 EXE 未获 Sony 签名。安装助手中的版本号为 `1.1.1`，Sony 基础固件仍为 `2.02`。本次改进安装预检和网易云已缓存列表的资源释放，未改动音频或蓝牙功能。

## 2. 按播放器现状准备 USB

备份音乐及个人文件，电量至少 50%。停止播放，退出第三方应用，只连接目标播放器，退出安卓模拟器。使用能传输数据的 USB 线。

| 当前状态 | 双击 EXE 之前 |
| --- | --- |
| 从未装过 Remix 的干净原厂机 | 选择**内部存储**并**开启** USB 大容量存储，等待 Windows 出现 WALKMAN 盘。无需 SD 卡、旧版或恢复档案 |
| 已核验的便携版 0.5.8、1.0.0 或早期测试版 1.1.0 | **关闭**共享，保持接线和 ADB 可用。用原电脑上次安装的 Windows 用户运行，助手自动查找升级记录 |
| 已核验的 1.1.1 | **关闭**共享。若确定需要同版本重装，再确认操作。重装会复用核验一致的文件并建立新事务 |
| 通过本项目恢复原厂且保留了旧事务 | **关闭**共享，保持 ADB 可用。按提示选择这台机器的完整原厂恢复目录，单独一份 JSON 不足以核验 |

首装预检遇到 WinError 21 或盘符暂未映射到设备时，助手会在同一播放器上自动重试。请保持接线。根目录已有的普通文件 `userdata.tar.gz` 会原样保留，缺少 `DevIcon.fil` 无需补建。

升级或重装依赖设备和电脑上匹配的完整记录。若显示的操作与预期不符，请取消并核对来源。切勿删除旧文件或清空 SD 卡来改变识别结果。

## 3. 选择备份并运行 Sony 更新

**如果 Sony 报 `0x80045214`，只退出报错的 Sony 窗口，保留 Remix 助手等待回执。** WALKMAN 仍显示更新进度条时，不要操作播放器、切换共享、拔线或重启。以助手最终核验结果为准。

1. 双击 EXE，确认 Windows 管理员提示。备份建议选「是」，保留 800 MiB 系统分区备份。只有明确选「否」才跳过此项。两种方式都会保留启动分区与被替换文件的备份。空间不足请取消，按助手提示检查内置盘。
2. 确认机型、版本、操作和所需空间。升级及重装时，**等助手提示再开启**内部存储共享。在 Sony 窗口核对机型并开始更新。不要重复点击、拔线或强制关机。
3. Sony 窗口提示更新完成后点「退出」，让 Remix 助手继续。首次安装或恢复原厂后重装还要部署应用，回到主界面后按提示关闭共享，等待正常激活重启。此时不要开始播放。
4. 播放器会自动导出安装回执。当助手提示「已收到回执」时，**只关闭播放器上的 USB 共享，保留数据线连接**。内置存储就绪后，助手还要检查文件和服务。
5. 等到助手显示「安装完成，回执和应用文件已核验」。确认没有文件传输后即可断开 USB。若卡在“正在准备”或收到错误，请按[当前阶段处理](FACTORY_WINDOWS.md)。不要重复运行更新。

## 4. 留好记录以便后续更新

保留电脑上 `%LOCALAPPDATA%\ZX300-Remix\portable\` 下的完整档案，以及播放器内置盘的安装记录、备份和隐藏文件。下次升级前请核对新版发布说明列出的适用来源。未知状态请保留现场，本版没有一键回滚。需要 AI 协助时可使用[安装提示词](../Agent_Install_Gudie.md)。

<details>
<summary>仅供维护旧事务时参考的早期构建格式</summary>

以下为旧统一构建器的目录和参数。仅用于理解历史资料。1.1.1 使用 `tools/build_portable.py`，切勿混用不同版本的安装或恢复入口。

- JSON 顶层含 `target`、`device_sha256`、`usb_serial_sha256`、非空 `native` 数组和可选 `stock`。所有路径相对构建工作目录或使用绝对路径。每条路线用独立的 16 位小写十六进制事务 ID。
- `native` 的每项有指向已验证 UPG 目录的 `package`。连续升级先用 `tools/remix_release.py` 的 `prior_from_verified` 从旧包、RX 和私有记录快照生成 `profile.release`，再构建新 UPG。更早保留的 RX 用 `older` 按事务 ID 提供 `request` 和 `receipt` 文件摘要。旧首装过渡路线提供 `from`、`first` 和 `bootstrap`，后两项为旧首装 ID 和引导包 SHA-256。
- `stock` 需要 `id`、`full`、`full_sha256`、`original`、`recovery`、`stock`、`retained_history`、`runtime_root` 和 `compat_archives`。分别传入完整载荷、固定来源的原厂 Wampy 引导 UPG、两套接口摘要、已核验的旧记录清单和两个运行库目录。现代运行库需带受校验的 `runtime-manifest.json`。兼容目录放置 [Python 3.8.10 x86 嵌入包](https://www.python.org/ftp/python/3.8.10/python-3.8.10-embed-win32.zip) 与 [Android 平台工具 30.0.5](https://dl.google.com/android/repository/platform-tools_r30.0.5-windows.zip)，构建器固定两个文件的 SHA-256。
- 所有路线必须绑定同一设备、相同目标及逐文件相同的公开内容。构建器重新解包核对，输出 EXE 和 `assembly.json`，不会访问播放器。报告中的 `release_ready=false` 表示仍需完成发布验收。

</details>
