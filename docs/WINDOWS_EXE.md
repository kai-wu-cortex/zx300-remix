# Remix EXE for Windows：预览版安装与续验

> 历史文档：这里的旧安装入口不用于新的 Windows 发布。0.5.7 自制向导已作废为新安装入口；请使用 [Sony 原版窗口路线](UNIFIED_WINDOWS.md)，并核对实际包的适用设备和状态。保留本文用于旧事务核对及恢复。

对应 [v0.5.6-windows-exe-preview.1](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.6-windows-exe-preview.1)。包内版本为 `0.5.6-stock-first-seek-local`。这是绑定**单台测试 NW-ZX300A、指定 Sony 2.02 状态和既有事务历史**的实验包；不是通用安装器，也不是 Sony 签名或认证的官方升级程序。

其他用户请使用 [v0.5.7 通用安装器](ONE_CLICK.md)。仅型号相同不能使用本包，**原测试设备完成安装后也不能重放本包作为升级**。未来升级须重新核对当前文件和历史事务，不能修改设备身份、接口哈希或删除旧记录来放行。

## 下载与校验

从同一预发布页面下载三个附件，保存到专用、可写的本地目录，不放进公共仓库或云同步目录：

- [ZX300-Remix-Stock-First-0.5.6-26384f288b464f6f.exe](https://github.com/kai-wu-cortex/zx300-remix/releases/download/v0.5.6-windows-exe-preview.1/ZX300-Remix-Stock-First-0.5.6-26384f288b464f6f.exe)
- [SHA256SUMS.txt](https://github.com/kai-wu-cortex/zx300-remix/releases/download/v0.5.6-windows-exe-preview.1/SHA256SUMS.txt)
- [README-Windows-EXE.md](https://github.com/kai-wu-cortex/zx300-remix/releases/download/v0.5.6-windows-exe-preview.1/README-Windows-EXE.md)

本发布不带通用 ZIP 的 `VALIDATION.json`，验证范围在上述 README 中。不要下载 GitHub 自动生成的 Source code ZIP 代替安装器，也不要把通用安装器的运行时或脚本覆盖进本包。

在 PowerShell 中进入该目录，先核对完整 SHA256：

```powershell
$Exe = '.\ZX300-Remix-Stock-First-0.5.6-26384f288b464f6f.exe'
$Expected = '1f18440890ef92adee98ef7579d855c4284576b93db5d2cf1cbc935a6dfac76d'
if ((Get-FileHash -LiteralPath $Exe -Algorithm SHA256).Hash -ne $Expected) {
    throw 'EXE SHA256 mismatch; stop'
}
& $Exe --check-package
if ($LASTEXITCODE -ne 0) { throw 'Package check failed; stop' }
```

附件 EXE 为 322007552 字节，必须同时与 `SHA256SUMS.txt` 中同名条目一致。SHA256 是完整性校验，不是独立发布者签名。`--check-package` 校验内嵌包，不写播放器；会在电脑解包运行时并创建日志。

## 安装前检查

仅当包对应的测试设备与历史状态匹配时执行。先检查 Windows、本地 USB 管理员访问权限、可靠供电和空间，停止播放；进入原厂 USB 大容量存储模式，只连接目标播放器。不要猜盘符或将另一存储卷当作播放器。

```powershell
& $Exe --preflight
if ($LASTEXITCODE -ne 0) { throw 'Preflight failed; preserve state and stop' }
```

无参数运行也只做预检。预检核对设备绑定和可从主机读取的条件；后续正常系统与 recovery 接口、完整包、历史事务和备份检查还会在各阶段执行。不能把初步预检通过说成所有后续阶段已验证。任何检查失败都保留现场，不修改清单、清空事务或直接手工触发升级。

已有 `first-transaction-26384f288b464f6f` 时，先用 `--status` 读取原记录并核对现状；不能再次执行 `--apply` 开始新事务。

## 备份策略与已授权执行

本实验协调器的写入入口要求**明确的 `--skip-system-backup`**，记录 `system_backup=explicit-skip`，不生成完整系统区域镜像。它仍强制保存并校验原始 boot 和被替换文件备份。它们不能代替整机恢复镜像或音乐库备份；本次测试者的跳过选择不能推定为其他用户的同意。需要安装器内置系统区域备份流程的用户应选择通用 Windows GUI。

只有身份、兼容性和事务检查通过，且用户已授权写入、重启与上述备份策略后，才执行：

```powershell
& $Exe --apply --skip-system-backup
```

流程为：Sony 2.02 原厂状态 → 受检查的两阶段 recovery 引导 → Wampy / root ADB → 完整 Remix 文件事务 → 一次正常激活重启。不要求 Walkman One。系统授权及实体操作由用户完成；按当前阶段提示切换 USB 模式，不在更新时拔线或重复按电源。

## 断连、续验与验收

保留同一 EXE、所在目录、所有运行时、日志、电脑和设备事务与备份。每次只运行一个协调器。

```powershell
& $Exe --status
# 核对原事务与设备现状后，从同一目录继续：
& $Exe --resume --skip-system-backup
```

`--status` **只读取电脑记录**，不能独立证明设备已完成。`--resume` 按原阶段继续；在尚未写入阶段可能继续执行已授权写入，并非所有阶段都是只读。已记录 `bootstrap-requested` 或 `activation-requested` 的阶段不重复发送对应请求。超时、ADB 消失或主界面恢复本身都不等于更新成功；不能删除事务后重跑来绕过停止条件。

电脑阶段为 `prepared → staging → staged → bootstrap-requested → bootstrap-ready → installing → installed → activation-requested → verified`。最终核对设备回执、913 个组件摘要、原件备份、历史事务完整性、`/system` 只读和启动服务；再由用户确认 Sony 界面、声音、蓝牙、网络及锁屏行为。不要用通用核心的 912 项清单替代本包清单。

本包实测完成了原厂恢复后的首次安装和文件核验，但激活后出现额外重启，内核日志记录 `fr_job` 请求重启，根因尚未定位。两次验收中断通过原 EXE 续验完成，没有再次请求引导或激活；**不能称为无中断安装或稳定性通过**。本轮各音质试听、FreeBuds 5、拖动缓存速度、下一首预取、锁屏续播、真实断电和新安装回退尚未实测。详细证据范围见 [发布说明](releases/v0.5.6-windows-exe-preview.1.md)。

## 备份位置与回退

以下路径相对于 EXE 所在目录；安装完成后也保留：

| 路径 | 内容 |
| --- | --- |
| `first-transaction-26384f288b464f6f/journal.json` | 主机阶段与包绑定记录，含私有安装状态 |
| `first-transaction-26384f288b464f6f/bootstrap-backup/` | 原厂 boot 等引导备份 |
| `first-transaction-26384f288b464f6f/remix-backup/` | 被替换文件、收据和对应机上备份信息 |
| `first-26384f288b464f6f-*.log`、`runtime-*/` | 主机日志与该次解包的运行环境 |

不要把这些目录上传到公共服务，也不要把账号、Cookie、蓝牙配对密钥或设备备份附在 issue 中。仅分享经过脱敏的必要错误摘要。

本 EXE **没有 `--rollback` 或通用卸载入口**。仅回退 Remix 文件时，使用该安装保留的配套 `installer/first_install.py`、运行时与同一设备的 `remix-backup`，先执行 `rollback --backup-dir <原备份目录>` 的预检；通过并获得回退授权后才加入 `--apply`。该回退保留 Wampy / ADB，不是完整原厂恢复，本轮未实测。

恢复完整原厂需针对当前状态建立并核对新的官方固件恢复事务，不能重放旧激活或旧首装记录。内部存储可访问且启动链仍有效时，根目录空文件 `ZX300_REMIX_DISABLE` 可在正常重启后禁用 Remix 启动；它不恢复系统分区，也不替代备份。
