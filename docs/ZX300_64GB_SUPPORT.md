# NW-ZX300 64GB 兼容性证据与验证边界

核验日期：2026-12-15。当前工作是源码候选与本机测试，**未在64GB播放器上刷写验证，未发布**。本机没有64GB测试设备。

本次新增对象仅为标准 **NW-ZX300 64GB，物理型号 ID `0x23000006`**。`0x23000007` 对应后来加入的 NW-ZX300G 128GB，不在本次开放范围。现有代码/上游数据库可能都将两者显示为 `NW-ZX300`；产品字符串不能代替物理型号 ID，也不能单凭它区分容量。

## 型号与容量来源

| 型号 ID | 产品 | 本次范围 | 来源 |
| --- | --- | --- | --- |
| `0x23000004` | NW-ZX300A 16GB | 既有对象 | [Rockbox 型号数据库](https://github.com/Rockbox/rockbox/blob/master/utils/nwztools/database/models.txt)、[新增 ZX300A 提交](https://github.com/Rockbox/rockbox/commit/2ae792c2f58d03cfacdf52d179ea571eff795ce3) |
| `0x23000006` | NW-ZX300 64GB | 本次源码候选 | [新增 ZX300 ID 提交](https://github.com/Rockbox/rockbox/commit/7eb240a28851c693b897c88cce9e10a7310b4f9e)、[Sony 官方容量规格](https://www.sony.jp/walkman/products/NW-ZX300/spec.html) |
| `0x23000007` | NW-ZX300G 128GB；数据库名称仍为 NW-ZX300 | 不开放 | [新增 ZX300G 提交及 `0x23000007` 补丁](https://github.com/Rockbox/rockbox/commit/110e3b43a07ad40ad521e0d1afb44fc4f52f6353)、[Sony 官方容量规格](https://www.sony.jp/walkman/products/NW-ZX300/spec.html) |

这些来源证明型号归属，不能证明每个型号的恢复分区、分区布局和 Remix 安装事务均已验证。

## 同一官方更新包实际证明了什么

[Sony 中国 2.02 支持页](https://service.sony.com.cn/download/firm/00002817.html)同时列出 NW-ZX300 和 NW-ZX300A，指向同一个 [NW-ZX300_V2_02.exe](https://walkman.update.sony.net/fw/pc/ZX300/NW-ZX300_V2_02.exe)。[Sony 国际支持页](https://www.sony.com/electronics/support/downloads/00016328)也将该版本列为 NW-ZX300 的更新。

开发工作区已展开的 `work/firmware-analysis/sony-updater/Data/Device/SWUpdate.xml`：

- 第7行的包名称是 `NW-ZX300Series`，第11行版本是 `2.02`，第12行使用单一 `NW_WM_FW.UPG`。
- 第20、30、40、50行列出 `NW-ZX300`；第25、35、45、55行列出 `NW-ZX300A`。
- 两个产品分别覆盖 `00000000`、`00010000`、`00020000`、`00030000` 四个 `SubIdentification`，共八个设备条目。
- XML 没有把固件路径分成16GB与64GB两份。`SubIdentification` 不是此处已证实的物理型号 ID 或容量编码，不能自行将它等同于 `0x23000006`。

官方 UPG 的 `work/firmware-analysis/sony-upg/0.bin` 第36–44行实际镜像列表包含 `boot.img`、`secro.img`、`logo.bin`、`tz.img`、`system.img`、`cm4.bin` 和更新背景图；这份更新脚本没有按 ZX300/ZX300A 选择另一份 boot 或 system。结合 XML 与官方说明，可确认它们共用本次2.02的 boot/system 更新镜像。

本次重新计算的本地摘要：

| 文件或内存计算对象 | 字节数 | SHA256 |
| --- | ---: | --- |
| 官方 EXE，两处本地副本一致 | 119173704 | `c8a533db5d3638407e93446f5702f2e1b641db05dd68790a76d2a05aa16a1c66` |
| `NW_WM_FW.UPG` | 117125312 | `a7be1b14505a50338caeb5c613a04aa93cdb2f219eb2b97f0243322ffb7d5a68` |
| `sony-images/system.img` | 838860800 | `7f49ad3c7740bfac35d5dc815d8dc1b529b90d682638adfc8f66111d30f832f7` |
| UPG 第2项 boot 镜像 | 7168000 | `6cefc5634e849d13b86b23d0e2ea1be2b213131fd3eb401a5c4f6f1a124e4aac` |
| 上述 boot 在内存中补零到16MiB | 16777216 | `7737764598a411c4c245356fb4a12ac2bf36711d7f00f195fe1c439bdb8deade` |

最后一项只证明镜像补零计算与现有 `installer/restore_evidence.py` 的基准一致；**它不是64GB播放器的 boot 分区读回记录**。原包可复核说明另见 [SONY_202_PROVENANCE.md](SONY_202_PROVENANCE.md)。

## recovery 和分区布局仍待64GB实机证据

官方脚本第150行有通用 `recovery.img` 处理分支，但第36–44行的实际镜像列表不包含它。因此，该官方2.02更新包不能证明两种容量出厂或现存 recovery 完全相同。

既有 `work/fw-recovery-inspect/metadata.json` 记录的 `e14d9c451cf216eff334aa200f9ac3903a789e8d20f57a520c2dfdb4a334a3fc` 与16GB开发路线的 recovery 常量一致。该元数据没有独立的64GB型号来源记录，**不得将它登记为64GB已验证 recovery**。恢复环境内的工具、启动脚本、挂载和临时空间假设也需要64GB来源证明。

官方更新脚本第59行注释给出 `android` 为800MiB、映射 `mmcblk0p19` 的示例；第60行实际动态读取 `/proc/dumchar_info`。示例不是64GB完整分区表。当前检查中的 p19=800MiB、p8/p9=16MiB及 `/emmc@android`、`/emmc@bootimg`、`/emmc@recovery` 的对应关系，不能仅因共用固件就视为跨容量已确认。

**本次仅完成64GB代码候选，不发布64GB首装 EXE；发布前须补齐64GB恢复环境、分区的独立只读证据及实机验收。** 这与源码能否离线构建候选是两件事：源码可接受 `0x23000006` 并生成候选，但仍要求通过同一套严格的接口/分区哈希、大小和节点映射守卫。复用这些守卫不等于已有16GB recovery 常量获得了64GB实机证明，不能将离线可构建写成可发布或首装已验证。

已有安装或恢复记录也必须属于该播放器并通过对应型号、身份、接口、分区及历史事务校验；不能借用16GB设备的记录或通过型号替换、跳过哈希来获得准入。源码测试验证规则的实现；候选发行须先满足证据门槛；真实设备的首次安装、正常启动、升级和恢复验证则提供另一层运行证据。三者不能互相替代。

## REA 技能与静态更新器分析

本次按本地 `work/rea-reference/.agents/skills/reverse-engineer-anything/SKILL.md` 及 `references/connection-and-recovery.md`、`references/native-and-artifacts.md` 执行。没有安装或更新分析软件，没有启动 Sony 更新器，也没有连接播放器。

已安装 `work/rea-cli` 中的 `rea-agents 7.0.0` 在启动时拒绝 PATH 中的 Node `24.14.0`；其要求为 Node `22.23.4+`（22.x）、`24.22.1+`（24.x）或 `26.12.1+`。错误保存在开发工作区 `outputs/sony-64gb-analysis/rea-cli-readiness.txt`。此次没有生成新的 REA Evidence ID，也没有绕过该运行时检查。

按技能允许的本地只读回退，用现有 Ghidra 12.2/JDK25对以下官方 PE 尝试限定分析型号相关字符串及交叉引用；工具输出位于开发工作区 `outputs/sony-64gb-analysis/`，不随发行包分发。Ghidra 结果属于普通静态分析证据，不能冒称 REA Evidence，也不表示观察到了64GB设备的运行时分支。

| 目标 | SHA256 |
| --- | --- |
| `sony-updater/SoftwareUpdateTool.exe` | `d79d6bbb8d6e743ff84c92e26bfe0541b12abef6bac3258910aee18465a5673f` |
| `sony-updater/Data/App/WmFwUpdater.dll` | `789d5df53f2bc9b8170518aa1bce83c292a35310dda4bda82e7e54e8e401250b` |

两个 PE 的基础分析均完成并保存数据库，单文件分析预算为90秒；但 Ghidra 的 Windows 资源分析器和自编交叉引用脚本加载失败。DLL 日志的直接错误是 Java 读取现有 `bcutil-jdk18on-1.86.jar` 时出现 `AccessDeniedException`；EXE 也报告脚本类加载失败，并有若干反汇编失败记录。因此此次没有取得可引用的交叉引用或反编译函数结果，不能凭进程退出码0宣称完整分析成功。详情保存在 `wm-analysis.log`、`exe-analysis.log`，未修改分析工具，也未扩大权限运行。

最后用普通 Node.js 脚本只读搜索两个 PE 的 ASCII/UTF-16LE 字节，并按 PE32 节表映射地址，结果保存为 `static-string-evidence.json`，复核脚本为 `inspect-static.mjs`。在 `SoftwareUpdateTool.exe` 的 `.rdata` 中观察到：

| 字符串 | 文件偏移 | 静态虚拟地址 |
| --- | --- | --- |
| `SWUpdate.xml`（UTF-16LE） | `0x1bd440` | `0x5bea40` |
| `DevicePropertyProductInfo`（UTF-16LE） | `0x1be1f8`、`0x1be6fe` | `0x5bf7f8`、`0x5bfcfe` |
| `SubIdentification`（UTF-16LE） | `0x1be240`、`0x1be74a` | `0x5bf840`、`0x5bfd4a` |
| `WmFwUpdater.dll`（ASCII） | `0x1bd39b` | `0x5be99b` |

这些观察佐证更新主程序包含相同配置文件名、字段名和 DLL 名称。限定字节搜索未在这两个 PE 中找到 `NW-ZX300` 明文，也未在 DLL 中找到上述 XML 字段名；这只是指定编码及字符串的搜索结果，不能推出它们完全不存在于其他编码、动态生成或间接调用中。字段实际如何比较、大小写和回退规则，仍未由调用链证明。

静态配置已能证明官方声明的产品集合和共用载荷。精确比较函数、产品信息与 `SubIdentification` 的运行时来源、所有失败分支，以及设备端恢复环境的行为，应分别保持为待核验事项；没有观察到的分支不能据字符串出现就判定已通过。

## 后续只读核验，不上传账号或序列号

1. 取得真实64GB机器后，先在播放器“本机信息”确认型号、容量、固件2.02；本地只读识别确认物理 ID 为 `0x23000006`。报告只保留型号与必要兼容字段，原始序列号、账号、配对记录和用户文件不外传。
2. 若设备已经具有用户合法启用的只读诊断通道，记录 boot/system/recovery 的设备节点、符号链接、大小和 SHA256，以及恢复环境关键工具/脚本摘要、挂载与临时空间信息。只分享这些去标识化兼容摘要；完整分区镜像和备份留在所有者电脑。
3. 普通 USB 存储视图只能证明暴露卷的状态，不能读取隐藏系统分区时就不能完成 recovery 证明。没有现成诊断条件的原厂机保留“未知”；不得为了取得证据刷写引导包、修改更新标志、安装提权程序或跳过安装器检查。
4. 64GB证据经审阅确认型号准入和兼容约束适用后，仍需另外安排真实首装、升级、恢复与回执验收。离线测试通过和共用官方包都不能提前替代这些验收；如实机任何哈希或布局不同，应先分析差异并建立有来源的兼容配置，不能降低守卫来放行。
