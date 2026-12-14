# zx300-remix

Sony Walkman ZX300 系列的社区适配工程：保留 Sony 原生界面，加入网易云音乐、手机蓝牙网络共享、wiliwili，以及可切换的 AstraPod / Rockbox 播放体验。

## 下载与安装路线

Windows 后续采用 **Sony 原版升级窗口的一键 EXE**：原版外壳、未修改的 `SoftwareUpdateTool.exe` / `WmFwUpdater.dll` 负责窗口、传输和激活，Remix 后台助手负责适配检查、备份策略、事务与 RXR1 完成回执。

**旧 v0.5.7 Windows 图形向导路线已作废，不再作为新安装、升级或新 Release 的推荐入口。** 历史文件保留用于已有事务的恢复。不要把 `ZX300-Remix-Installer.exe`、旧 ZIP 向导、0.5.6 控制台 Preview 1 或不含固件的外壳预览，当成本次 Sony 窗口 EXE。

当前正在准备 `0.5.8` Sony 窗口预发布。发布前须人工核对实际 EXE；以 [Releases](https://github.com/kai-wu-cortex/zx300-remix/releases) 的附件清单和 SHA-256 为准，源码 ZIP 不是安装包。状态与验证边界见 [0.5.8 发布记录](docs/releases/v0.5.8-sony-exe-preview.1.md)。

目前安装器仍绑定测试 NW-ZX300A、Sony 2.02 接口与已知事务，**不是适用于所有 ZX300 的通用安装包**。保留 Sony 系统，不要求先刷 Walkman One。未知设备、接口哈希不符或旧事务冲突必须拒绝，不能放宽检查。Sony 原版界面不代表 Sony 发布或签名；重打包 EXE 为未签名社区测试包。

- [Sony 窗口安装与升级说明](docs/UNIFIED_WINDOWS.md)
- [原版外壳与本机验证范围](docs/OFFICIAL_STYLE_INSTALLER.md)
- [Windows 7 / 8 / 10 / 11 兼容目标与已测状态](docs/WINDOWS_HOST_COMPAT.md)
- [Agent 安装指导](Agent_Install_Gudie.md)

原生升级不要求用户敲 ADB 命令。原厂首装只有在 EXE 包含匹配的首装路线时才允许，现有实现是 Sony 窗口引导加内置 ADB 续装；不能宣称纯 UPG 首装已通用验收。当前 Windows 11 单机证据不能替代 Windows 7、8、10 或其他设备实测。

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

选择 Release 明确列出的 Sony 窗口 EXE 和同版校验表，核对适用机型、来源版本及事务。备份策略默认为完整系统区域备份；仅可明确选择并记录跳过，boot 和被替换文件仍须备份。安装期间停止播放，按窗口提示启用 USB 存储，保持供电和数据线连接。最终以正常启动后的 RXR1、文件清单及服务校验通过为完成依据。

中断后保留电脑记录、设备事务、旧 UPG 和备份，先读取状态，不重复激活、不删除记录重装。已有 Remix 必须走匹配的升级或修复路线。需要 Agent 协助时请使用 [Agent_Install_Gudie.md](Agent_Install_Gudie.md)。

Mac 和 CLI 的历史资料见 [Mac](docs/MACOS.md) 与 [CLI](docs/FIRST_INSTALL.md)，不属于本次 Windows Sony 窗口 EXE 的验收范围。[v0.5.7 固定版本资料](https://github.com/kai-wu-cortex/zx300-remix/tree/v0.5.7)仅供旧事务核对与维护，不作为新版安装入口。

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
