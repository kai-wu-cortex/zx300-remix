# Remix 1.3 的适用范围、备份与恢复

**原厂首装尚未完成真机验证。请勿下载 v1.1 附件进行原厂首装。** 按 [Windows 安装步骤](UNIFIED_WINDOWS.md) 核对 [ZX300-Remix-1.3-Sony-Windows.exe](https://github.com/kai-wu-cortex/zx300-remix/releases/download/v1.3/ZX300-Remix-1.3-Sony-Windows.exe) 和同批 [SHA256SUMS.txt](https://github.com/kai-wu-cortex/zx300-remix/releases/download/v1.3/SHA256SUMS.txt)。安装器使用 Sony 原版更新组件，由社区重新封装，未经 Sony 签名。应用清单和电脑端验收记录中的版本为 `1.3.0`。版本号 `2.02` 指播放器上的 Sony 固件。

## 哪些设备需要原来的记录

安装包不预置个人序列号或某台机器的备份。运行时，助手核对唯一连接的设备、固件接口和本机记录。每次通过核验的写入都会生成只适用于该设备的新请求。电脑上的恢复档案或便携版安装记录是核验来源的一部分，不能借用别人的档案。

目前仅支持 Sony 2.02 的 NW-ZX300A（16 GB，机型 ID `0x23000004`），并须满足下列条件之一。

- 从未改装的原厂机可以走[首装测试流程](FACTORY_WINDOWS.md)。开启内置 USB 存储共享，不用 SD 卡或历史记录。首次引导由设备另行核验原厂接口和备份。
- 通过本项目恢复到原厂后重装，需要包含 `stock-verification.json`、原件、清单及日志的完整恢复目录。播放器上对应的历史事务、回执和备份仍须保留。
- 已核验的便携版 0.5.8、1.0.0、1.1.0、1.1.1 和 1.2.0 可升级，1.3.0 支持同版重装。原电脑的 `verified.json`、事务日志、上次的文件清单须与设备端记录相符。可见的应用版本号不能单独证明安装来源。

标准 NW-ZX300（包括 64 GB 版，机型 ID 为 `0x23000006` 或 `0x23000007`）的分区和恢复环境尚未独立核验，不能使用 ZX300A 的安装包。Walkman One、其他基础固件或无法核实历史的旧安装也不适用。

## 哪些资料需要保留

系统分区默认完整备份，额外占用 800 MiB。仅在用户明确选择「否」时记录 `explicit-skip` 并省略这份镜像。两种方式都保留启动分区和被替换的文件。请自行备份音乐及个人文件。实际空间预算以助手核对结果为准。

| 位置 | 用途 |
| --- | --- |
| 原厂恢复目录 | 完整保留 `stock-verification.json` 和同目录的所有原始材料 |
| `%LOCALAPPDATA%\ZX300-Remix\portable\<设备摘要>\<事务号>\` | 电脑端的 `journal.json`、`events.jsonl`、备份和验收后的 `verified.json`。可能需要管理员权限 |
| `/contents/ZX300-FIRST-<事务号>/` 和 `/contents/ZX300-Remix-Bootstrap-Backup/` | 重装引导记录和原厂启动分区备份 |
| `/contents/RX<事务号>/` | 本次请求、原件备份、`result.txt` 和 `host-confirmed.txt`。选择完整备份且安装成功后，系统镜像保存在此目录的 `system-before.img` |

设备和电脑上的历史事务、请求文件与备份需要一并保留。请勿公开原始文件、账号、配对资料和个人媒体。反馈问题时可提供已脱敏的报错文字、操作阶段、机型和 Windows 版本。

## 怎样判断完成或处理中断

- Sony 更新窗口显示完成时点「退出」。保持连接，等助手继续核验。助手收到 RXR1 回执后还要检查文件和服务。通过后，电脑端才会写入 `verified.json`，并把 `journal.json` 的阶段设为 `verified`。
- 若更新中断或结果未知，先在原电脑执行[管理员只读检查](UPDATE_STALLED.md)。不能用 1.3 接续旧包未完成的事务。保留原 EXE 和所有原件，请勿重复启动安装器、删除记录、清除锁或修改版本号。
- 若 Sony 报 `0x80045214`，只退出报错的 Sony 窗口，保留助手等待回执。WALKMAN 仍显示更新进度条时，禁止操作播放器、拔线或重启。其他提示请按[异常处理指南](FACTORY_WINDOWS.md)核对。
- 1.3 不提供一键回滚。要恢复原厂，先确认当前启动状态，核对同一设备和同一事务的原件、备份摘要与对应的恢复流程。选择跳过系统分区备份时，启动分区和文件备份不包含完整系统镜像。不要套用其他播放器或上次事务的备份。
- 设备无法正常启动、无法回连或记录互相冲突时，请保留现场，停止重复写入并联系维护者核对。

## 仅供维护者使用的接续检查

仅针对已完成 Sony 更新并正常回连、主机状态为 awaiting-device、原请求已保存在电脑且新 RX 内只有匹配的 boot-before.img 的情况。助手复核原始恢复记录、原请求、引导包、生成镜像、启动分区、全部旧回执与备份。只有全部相符时，才能不重新启动 Sony 更新器而传输应用。

在已逐文件核验的同版修正版解包目录，用内置 Python 运行 installer/portable_host.py --check-continuation 原事务号 --restore 本机恢复目录，执行只读核对。获授权后仅对同一事务使用 --resume-application，程序将重复所有核对，沿用原备份选择。此维护入口只接受首笔恢复后重装记录，不能处理已传输请求、应用暂存中断、激活后失联或未知历史。存在这些情况时保留现场，先只读核对。不删除部分文件，不改写阶段。

## 技术验证

- `tools/build_portable.py` 按文件清单封装并解包核对，使用内置运行库执行只读自检。外层 EXE 不接受只读预检参数。运行库来源见 [Windows 运行库声明](../LICENSES/WINDOWS-RUNTIME.md)。
- 如需只读检查，请在同版且已经核验的解包目录运行 `runtime/python/python.exe -I -B installer/portable_host.py --preflight`。重装检查需附加 `--restore 本机恢复目录`。参数 `--skip-system-backup` 只用于计算跳过分区备份时的空间，不授权写入。重装时可通过 `ZX300_RESTORE_DIRECTORY` 提示助手查找本机恢复目录，所有验证仍须通过。
- `installer/portable_upgrade.py` 固定受支持的来源清单摘要。`installer/portable_contract.py` 固定目标、应用载荷与设备接口。升级前核对正常和恢复环境、实际文件、备份和历史，拒绝未知来源、降级和未经审核的文件删除。
- `tools/inspect_distribution_device.py` 可对指定盘符进行有限的只读盘点。`installer/distribution_admission.py` 只分类，`source_verified` 只说明已识别来源。不能使用这两个工具的结果代替安装器的完整检查。
- 对新增机型，需要独立核对固件接口、分区布局和恢复材料。不同 Windows 环境仍需分别验证驱动、真实更新窗口与回执，见[兼容性记录](WINDOWS_HOST_COMPAT.md)。
