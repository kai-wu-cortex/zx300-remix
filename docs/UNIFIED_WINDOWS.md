# Remix 1.0 · Windows 重装与升级

**请先确认自己有这台播放器的记录。** 安装器在连接后识别设备。支持范围限定为 Sony 2.02 的 NW-ZX300A，机型 ID 为 `0x23000004`。不能借用其他设备的档案。

| 你要进行的操作 | 需要什么 |
| --- | --- |
| 恢复原厂后重装 | 此机曾通过本项目恢复到 Sony 2.02。电脑保留完整的恢复目录，包含 `stock-verification.json`、原始备份、清单和日志。设备保留此前的安装记录 |
| 从便携版 0.5.8 升级 | 在上次完成验收的 Windows 用户环境中运行。电脑保留 `verified.json` 和配套记录。播放器上的文件、历史回执和备份完整 |
| 检查已安装的 1.0 | 助手核对当前安装后停止，不会重新写入 |

**不支持**从未安装过 Remix 的原厂机、标准 NW-ZX300、Walkman One、其他来源的旧版本，以及没有匹配档案的设备。请勿删除旧记录或使用已撤下的安装器。此前便携版 0.5.8 在一台 NW-ZX300A 上接续完成了重装，1.0 尚未经过实机写入验证。

## 1. 下载与核对

从 [GitHub Release v1.0](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v1.0) 的附件中下载 `ZX300-Remix-1.0-Sony-Windows.exe` 和 `SHA256SUMS.txt`。在保存这两个文件的目录中打开 PowerShell，运行以下命令。

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\ZX300-Remix-1.0-Sony-Windows.exe' | Select-Object -ExpandProperty Hash
Get-Content -LiteralPath '.\SHA256SUMS.txt'
```

核对输出中对应 EXE 的 64 位十六进制摘要，忽略大小写。任何字符不一致都请停止。摘要用于检查文件完整性。该 EXE 使用原版 Sony 更新组件，由社区重新封装，未获 Sony 签名。发布版本为 1.0，内部记录使用 `1.0.0`，Sony 基础固件仍为 `2.02`。

## 2. 准备和选择备份

1. 另外备份音乐和个人文件。保持可靠供电，播放器电量至少 50%。确认 [Windows 驱动](WINDOWS_HOST_COMPAT.md) 正常。
2. 只连接目标播放器。停止播放，退出第三方应用。保持 USB 调试可用，**先关闭 USB 大容量存储**。
3. 双击 EXE，确认 Windows 权限提示。程序内置 Python 和 ADB，不需要手动执行设备命令。升级会自动查找上次的便携版记录。重装时请选择专用恢复目录内的 `stock-verification.json`。仅复制这一份文件无法通过检查。
4. 建议选「是」保留完整系统分区备份，需额外 800 MiB。只有明确选择「否」才跳过系统分区备份。两种方式都会备份启动分区和被替换文件。
5. 助手核对机型、接口、历史记录、可用空间和本次操作类型。请核对确认框是否符合预期。若本来要升级却被要求选恢复档案，请取消并检查原电脑上的安装记录。

## 3. 在 Sony 窗口更新

1. **等助手提示后再开启 USB 大容量存储**。电脑识别到 WALKMAN 内部盘后会打开 Sony 更新窗口。在该窗口核对机型并按提示更新。
2. 保持 USB 连接。Sony 窗口提示更新完成时点「退出」，让后台助手继续。请勿重新打开 EXE。
3. 恢复原厂后重装时，回到 Sony 主界面后按提示关闭共享。等待助手核验引导、提交应用并进行正常激活重启。升级会直接进入启动回执核验。
4. 等待播放器自动导出 USB 存储。助手确认回执并提示关闭共享时，**只关闭共享，保留数据线连接**。请等到助手显示「安装完成，回执和应用文件已核验」后再拔线。

## 4. 出现异常时

- 更新中请勿拔线或强制关机。Sony 窗口关闭、USB 暂时消失、长时间等待均不足以判断安装结果。
- 找不到记录、检测到未完成事务或更新报错时，请保留电脑目录、设备上的安装记录和所有备份。记下报错文字与最后一步，不要重复启动更新。
- 本版没有一键回滚。请根据[记录和恢复说明](PUBLIC_WINDOWS_DISTRIBUTION.md)确认对应事务。不要公开账号、原始日志或备份。

<details>
<summary>仅供维护旧事务时参考的早期构建格式</summary>

以下为旧统一构建器的目录和参数。仅用于理解历史资料。1.0 使用 `tools/build_portable.py`，切勿混用两个版本的安装或恢复入口。

- JSON 顶层含 `target`、`device_sha256`、`usb_serial_sha256`、非空 `native` 数组和可选 `stock`。所有路径相对构建工作目录或使用绝对路径。每条路线用独立的 16 位小写十六进制事务 ID。
- `native` 的每项有指向已验证 UPG 目录的 `package`。连续升级先用 `tools/remix_release.py` 的 `prior_from_verified` 从旧包、RX 和私有记录快照生成 `profile.release`，再构建新 UPG。更早保留的 RX 用 `older` 按事务 ID 提供 `request` 和 `receipt` 文件摘要。旧首装过渡路线提供 `from`、`first` 和 `bootstrap`，后两项为旧首装 ID 和引导包 SHA-256。
- `stock` 需要 `id`、`full`、`full_sha256`、`original`、`recovery`、`stock`、`retained_history`、`runtime_root` 和 `compat_archives`。分别传入完整载荷、固定来源的原厂 Wampy 引导 UPG、两套接口摘要、已核验的旧记录清单和两个运行库目录。现代运行库需带受校验的 `runtime-manifest.json`。兼容目录放置 [Python 3.8.10 x86 嵌入包](https://www.python.org/ftp/python/3.8.10/python-3.8.10-embed-win32.zip) 与 [Android 平台工具 30.0.5](https://dl.google.com/android/repository/platform-tools_r30.0.5-windows.zip)，构建器固定两个文件的 SHA-256。
- 所有路线必须绑定同一设备、相同目标及逐文件相同的公开内容。构建器重新解包核对，输出 EXE 和 `assembly.json`，不会访问播放器。报告中的 `release_ready=false` 表示仍需完成发布验收。

</details>
