# zx300-remix

Sony Walkman ZX300 系列的社区适配工程：保留 Sony 原生界面，加入网易云音乐、手机蓝牙网络共享、wiliwili，以及可切换的 AstraPod / Rockbox 播放体验。

## 下载与安装路线

默认保留 Sony 系统，**不要求先刷 Walkman One**。安装前必须核对机型、固件接口、备份策略和既有事务。

原版 Sony Windows EXE 壳的 Remix 升级目前仅在一台已装 Remix 的 ZX300A 上完成绑定实测，仍是开发候选；干净原厂首装和 Windows 7 尚未验收。见[原版外壳开发状态](docs/OFFICIAL_STYLE_INSTALLER.md)。

原生 EXE 开发版以 Windows 7 SP1、8、8.1、10、11 为目标，提供无固件环境检测程序。查看[各系统验证状态](docs/WINDOWS_HOST_COMPAT.md)。此项改动不改变已发布通用向导的系统要求。

[统一 EXE 开发版](docs/UNIFIED_WINDOWS.md) 可按绑定的设备记录选择原厂首装、旧版升级或同版修复。首装含旧版 Windows 兼容运行库，尚未完成各系统真机验收。

| 发布 | 适用范围 | 下载与指导 |
| --- | --- | --- |
| **v0.5.7 通用安装器** | Windows GUI、macOS GUI、CLI；核心 v0.4.0，仍须通过设备兼容检查 | [Release](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.7) · [Windows](docs/ONE_CLICK.md) · [Mac](docs/MACOS.md) · [CLI](docs/FIRST_INSTALL.md) |
| **Remix EXE for Windows · 0.5.6 Preview 1** | 仅绑定单台测试 ZX300A、指定原厂状态和既有事务历史；不能用于其他设备或作为通用升级 | [EXE 预发布](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.6-windows-exe-preview.1) · [EXE 安装与续验](docs/WINDOWS_EXE.md) · [实测说明](docs/releases/v0.5.6-windows-exe-preview.1.md) |

v0.5.7 Windows 向导整合系统区域备份、Wampy v1.14.1、自动开启 ADB、Remix 安装和回退；支持明确选择跳过系统区域备份，并保留 boot 与被替换文件备份。Mac 仍需先完成 Wampy / root ADB 引导。三平台本版均修复写入前 Wampy 文件占用检查，保留 LF 脚本和原事务续装保护；**已有 Remix 不应重新走首次安装，通用覆盖升级尚不支持。**

EXE 预览包已在一台 NW-ZX300A 上完成官方 2.02 恢复后的首次安装，913 个组件及原件备份校验通过。此结果不代表 v0.5.7 GUI 的干净 Windows 驱动安装、其他设备或所有固件已经实测通过。预览包包含音质标签、蓝牙修复和拖动位置优先缓存，**没有启用新的 Sony 原生流式后端**；不能据此宣称全链路硬件解码或音效通过。

**已知问题：启动稳定性尚未通过。** EXE 激活后发生一次额外系统重启，上一轮内核日志记录 `fr_job` 请求重启，根因未定位。本轮试听、FreeBuds 5、各音质、缓存速度、预取、锁屏续播、断电和回退仍待验收。历史偶发重启也未确认修复，见 [预览版实测记录](docs/releases/v0.5.6-windows-exe-preview.1.md)与 [v0.4.0 发布说明](docs/RELEASE_0.4.0.md)。

## 已整理的功能

| 模块 | 当前内容 |
| --- | --- |
| Sony 原生界面 | 首页网易云 / wiliwili 入口；横向分页、列表惯性、CoverFlow 与绘制节奏优化 |
| 网易云音乐 | 搜索、二维码登录与会话保存、收藏、歌词、串流播放、上一首/下一首、硬件音量、离线缓存与清理 |
| 蓝牙 PAN | 安卓网络共享与 iPhone 个人热点、选择手机、配对、重连与保活；网易云与 wiliwili 共用连接 |
| wiliwili | ZX300 触控与惯性、顶部 Tab、硬件键、缓存离线播放、全屏横屏、约 1/3 屏幕的视频预览和大号全屏按钮 |
| AstraPod | Rockbox hosted port，ZX300 音频/触屏/GPU 适配、Classic / Apple Music / nano 风格、歌词和封面交互 |

网易云播放页点“歌词”或轻点专辑封面，会立即定位当前播放句；换句采用渐变与平滑移动。手动翻看歌词后，停止滚动约 3.2 秒恢复跟随；点歌词可跳转到该句。长按封面仍可查看全屏封面。

当前源码在网易云「设置 → 关于作者」提供项目地址与第三方项目二维码。在线播放和预加载完成并校验通过后，歌曲保存到内置存储的 `MUSIC/NetEase/`。在 Sony 端更新音乐库后，可按文件夹查看。清理临时缓存会停止播放并保留完整歌曲。详见[保存规则与验证方法](docs/NETEASE_LIBRARY.md)。

v0.4.0 已包含 [Sony 蓝牙耳机输出与锁屏播放](docs/BLUETOOTH_AUDIO.md)、[热点＋蓝牙耳机同时串流](docs/PAN_A2DP_EXPERIMENT.md)、[下载重试与进度恢复](docs/DOWNLOAD_RECOVERY.md)、[封面缓存](docs/COVER_ART_CACHE.md)和[连拼输入与歌词动画](docs/CHINESE_INPUT_AND_LYRICS.md)。热点＋耳机共存仍是实验功能。

60 FPS 是优化目标，并非全界面保证。蓝牙吞吐、视频软解码和图片加载仍会影响帧时间。PCM 所有收发组合、不同耳机/蓝牙设备以及长时间待机并未全部验证。手机扫描可能发现不了当前不可发现的设备；已保存设备可直接重连。

## 给使用者

希望让 Codex、Claude Code、Cursor 等 Agent 协助安装？请把根目录的 [Agent_Install_Gudie.md](Agent_Install_Gudie.md) 交给它。指南包含可复制的提示词、Windows/Mac/CLI 路线判断、下载校验、备份、安装验证和断线回退；需要本机 USB 访问能力；系统区域备份可按 GUI 明确选项跳过，机型、哈希和上游引导条件仍须满足。

最新源码增加 [iPhone 蓝牙个人热点适配](docs/IPHONE_PAN.md)，已在开发设备验证 DHCP、B 站与网易云 HTTPS 和账号读取。v0.4.0 安装包已纳入此更新；不同 iOS 版本及长期待机仍需验证。

新增 [macOS 图形化安装器](docs/MACOS.md)：内置 Python/ADB，支持 Apple Silicon 与 Intel，提供设备检查、离线包校验、备份、安装、重启验证和恢复界面。**目前要求已完成 Wampy 引导并开启 root ADB；原厂系统即可，不要求 Walkman One；Mac 版尚不能从无 Wampy/ADB 的 USB 大容量存储状态完成首次引导。**

[Windows 图形化安装器](docs/ONE_CLICK.md)：下载 [v0.5.7 Windows x64 ZIP](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.7)，完整解压后双击 **ZX300-Remix-Installer.exe**。Python、ADB、备份与驱动组件、Wampy 和 ARM 运行库均已内置，无须敲命令。保留默认备份时，按界面提示操作实体键进入备份模式。

Windows 普通用户使用上面的 v0.5.7 向导；ZIP 内的 `ZX300-Remix-Installer.exe` 与独立的 `ZX300-Remix-Stock-First-*.exe` 预览包不是同一入口。以下命令仅为通用 CLI / Mac 分阶段流程，EXE 预览版按其[专用指南](docs/WINDOWS_EXE.md)操作。

默认流程：**备份 → 原厂 Sony 系统安装 Wampy v1.14.1 → 开启 ADB 并重启 → 安装 ZX300 Remix**。不需要刷 Walkman One。依据 [Wampy 官方 ZX300 支持表](https://github.com/unknown321/wampy/blob/v1.14.1/README.md#device-support)，原厂与 Walkman One 均受支持。按 [完整安装说明](docs/FIRST_INSTALL.md)操作；只有已使用 Walkman One 的用户才走[可选路线](docs/WALKMAN_ONE.md)。从 [v0.5.7 Release](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.7) 下载所用平台的完整离线 ZIP 和校验表（无需单独下载 core）：

```sh
python3 installer/first_install.py prepare --base stock --out prepared
```

`--base stock` 从离线包中复制并校验原厂 ZX300 对应的 Wampy 安装/卸载文件及完整 Remix，不会改刷 Walkman One。Windows 的 Wampy 安装器选择 NW-ZX300，询问是否安装 Walkman One 时选择 No；按上游提示完成两次重启。已有 Walkman One 的设备才用 `--base walkman-one`，不要混用两种包。

```sh
python3 installer/first_install.py --serial YOUR_ADB_SERIAL doctor
python3 installer/first_install.py --serial YOUR_ADB_SERIAL install prepared/zx300-remix-full.zip --backup-dir backups/my-zx300
# 上一条只检查；停止播放后正式安装：
python3 installer/first_install.py --serial YOUR_ADB_SERIAL install prepared/zx300-remix-full.zip --backup-dir backups/my-zx300 --apply
```

回退使用同一台设备的电脑备份：

```sh
python3 installer/first_install.py --serial YOUR_ADB_SERIAL rollback --backup-dir backups/my-zx300
# 预检通过且已授权回退后：
python3 installer/first_install.py --serial YOUR_ADB_SERIAL rollback --backup-dir backups/my-zx300 --apply
```

回退到安装 Remix 前的 Wampy/Sony 环境，保留用户账号和媒体缓存。Windows v0.5.7 可使用 [卸载与原厂恢复向导](docs/UNINSTALL.md)；还原的是保存的 Sony 文件与启动环境，不是整机分区重刷。已安装开发版的机器不能用首次安装器覆盖；旧 v0.1 UI 更新工具仍见 [增量安装说明](docs/INSTALL.md)。

## 给开发者

- `patches/astrapod-zx300.patch`：相对锁定上游的完整当前改动，包含新增源码。
- `patches/wiliwili-zx300/`：wiliwili、borealis、SDL 和 cpr 的改动及精确版本。
- `resources/`：原创 Sony 注入界面与网易云 QML、字体和拼音数据。
- `tools/`：C/C++ 桥接、PAN、音频、显示接管、测帧与构建工具。
- `tests/`：手势、缓存、音频、账号协议与 QML 回归。
- `installer/`：完整首次安装/回退，以及旧版增量更新入口。

```sh
python3 scripts/fetch_sources.py astrapod
python3 scripts/fetch_sources.py wiliwili
python3 scripts/package_ui.py
python3 -m unittest discover -s installer/tests -v
```

完整 ARM 编译仍需要建立交叉工具链、匹配的依赖和用户自己设备的厂商运行库；历史构建脚本保留了 `/opt/zx300-toolchain` 等布局。它们不是一键固件生成器。见 [构建与依赖](docs/BUILD.md)、[模块与验证状态](docs/ARCHITECTURE.md)。

## 许可与分发

遵循 [LICENSE](LICENSE) 和各组件上游许可。BTstack 为**个人/非商业用途限制许可**，商业使用另行授权；不能把整个集合宣称为可任意商用的 MIT 项目。

不提供 Sony 签名的整机恢复镜像；引导组件的来源与范围见对应安装说明。发布附件不含个人设备备份、账号、Cookie、配对密钥、个人媒体或私人设备日志。Apple 原版图标/字体/固件不随包分发，设备厂商驱动使用匹配设备上的版本。nano 风格保留程序绘制的后备界面，原版素材需要使用者自行提供；外观可能与私人开发版不同。本项目与 Sony、Apple、网易和哔哩哔哩无隶属关系。

网易云右上角的输出快捷菜单支持 3.5 mm、4.4 mm 平衡、Sony 蓝牙及热点 + 蓝牙耳机；切换会保留当前歌曲和进度并自动续播，暂停状态也会保留。验证范围见 [音频输出说明](docs/AUDIO_OUTPUT.md)。
