# zx300-remix

Sony Walkman ZX300 系列的社区适配工程：保留 Sony 原生界面，加入网易云音乐、手机蓝牙网络共享、wiliwili，以及可切换的 AstraPod / Rockbox 播放体验。

**v0.4.0 已提供完整首次安装工具和核心包**：原厂机先使用固定版本 Wampy 引导，再安装全部应用组件；也提供 Walkman One 引导选项。包含机型/接口检查、电脑与机上备份、回退和紧急禁用。

这是社区正式 Release（非预发布），但**尚未完成干净原厂设备的端到端安装实测**。接受三个 ZX300 系列型号 ID 还不等于所有固件兼容；接口哈希不匹配会停止。不提供 Sony 签名整机镜像。

**已知问题：Sony 界面仍存在偶发退出后自动重启，日志发现内存压力，但尚未证明是 OOM 或定位根因。正式 Release 不代表该问题已经修复。** 详见 [v0.4.0 发布说明](docs/RELEASE_0.4.0.md)。

## 已整理的功能

| 模块 | 当前内容 |
| --- | --- |
| Sony 原生界面 | 首页网易云 / wiliwili 入口；横向分页、列表惯性、CoverFlow 与绘制节奏优化 |
| 网易云音乐 | 搜索、二维码登录与会话保存、收藏、歌词、串流播放、上一首/下一首、硬件音量、离线缓存与清理 |
| 蓝牙 PAN | 安卓网络共享与 iPhone 个人热点、选择手机、配对、重连与保活；网易云与 wiliwili 共用连接 |
| wiliwili | ZX300 触控与惯性、顶部 Tab、硬件键、缓存离线播放、全屏横屏、约 1/3 屏幕的视频预览和大号全屏按钮 |
| AstraPod | Rockbox hosted port，ZX300 音频/触屏/GPU 适配、Classic / Apple Music / nano 风格、歌词和封面交互 |

网易云播放页点“歌词”或轻点专辑封面，会立即定位当前播放句；换句采用渐变与平滑移动。手动翻看歌词后，停止滚动约 3.2 秒恢复跟随；点歌词可跳转到该句。长按封面仍可查看全屏封面。

v0.4.0 已包含 [Sony 蓝牙耳机输出与锁屏播放](docs/BLUETOOTH_AUDIO.md)、[热点＋蓝牙耳机同时串流](docs/PAN_A2DP_EXPERIMENT.md)、[下载重试与进度恢复](docs/DOWNLOAD_RECOVERY.md)、[封面缓存](docs/COVER_ART_CACHE.md)和[连拼输入与歌词动画](docs/CHINESE_INPUT_AND_LYRICS.md)。热点＋耳机共存仍是实验功能。

60 FPS 是优化目标，并非全界面保证。蓝牙吞吐、视频软解码和图片加载仍会影响帧时间。PCM 所有收发组合、不同耳机/蓝牙设备以及长时间待机并未全部验证。手机扫描可能发现不了当前不可发现的设备；已保存设备可直接重连。

## 给使用者

希望让 Codex、Claude Code、Cursor 等 Agent 协助安装？请把根目录的 [Agent_Install_Gudie.md](Agent_Install_Gudie.md) 交给它。指南包含可复制的提示词、Windows/Mac/CLI 路线判断、下载校验、备份、安装验证和断线回退；需要本机 USB 访问能力，不能跳过人工备份与上游引导条件。

最新源码增加 [iPhone 蓝牙个人热点适配](docs/IPHONE_PAN.md)，已在开发设备验证 DHCP、B 站与网易云 HTTPS 和账号读取。v0.4.0 安装包已纳入此更新；不同 iOS 版本及长期待机仍需验证。

新增 [macOS 图形化安装器](docs/MACOS.md)：内置 Python/ADB，支持 Apple Silicon 与 Intel，提供设备检查、下载、备份、安装、重启验证和恢复界面。**目前要求已完成 Wampy 引导并开启 root ADB；Mac 版尚不能从仅有 Walkman One 的 USB 大容量存储状态完成首次引导。**

新增 [Windows 一键安装包（内置 Python/ADB，实验版）](docs/ONE_CLICK.md)：刷好 Walkman One 后，下载 [v0.4.0 Windows x64 ZIP](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.4.0)，完整解压并双击 `Install-Walkman-One.cmd`。无需安装 Python、ADB 或配置 PATH；程序串联 Wampy、USB ADB、Remix 和启动检查。仍需联网、原厂备份和管理员授权。干净设备的全链路刷写及 Windows USB 驱动识别尚未完成实测；下方保留分步骤流程。

对外主流程：**备份 → Walkman One（ZX300 版）→ 配套 Wampy v1.14.1 → 开启 ADB 并重启 → Remix 脚本**。先读 [Walkman One 安装指引](docs/WALKMAN_ONE.md)，备份及回退细节见 [完整安装说明](docs/FIRST_INSTALL.md)。从 [v0.4.0 Release](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.4.0) 下载工具包、core 包和校验表：

```sh
python3 installer/first_install.py prepare --base walkman-one --core zx300-remix-core-0.4.0.zip --out prepared
```

`--base walkman-one` 表示设备已经装好 Walkman One；prepare 不会安装 Walkman One，只准备配套 Wampy 引导/卸载工具和 Remix 完整离线包。先备份原厂分区，安装 Walkman One，再安装其配套 Wampy v1.14.1、开启 ADB 并重启，然后检查及安装。保留原厂固件的替代路径使用 `--base stock`，见完整说明。

```sh
python3 installer/first_install.py --serial YOUR_ADB_SERIAL doctor
python3 installer/first_install.py --serial YOUR_ADB_SERIAL install prepared/zx300-remix-full.zip --backup-dir backups/my-zx300
# 上一条只检查；停止播放后正式安装：
python3 installer/first_install.py --serial YOUR_ADB_SERIAL install prepared/zx300-remix-full.zip --backup-dir backups/my-zx300 --apply
```

回退使用同一台设备的电脑备份：

```sh
python3 installer/first_install.py --serial YOUR_ADB_SERIAL rollback --backup-dir backups/my-zx300 --apply
```

回退到安装 Remix 前的 Wampy/Sony 环境，保留用户账号和媒体缓存。返回完全原厂还要使用匹配的上游卸载/恢复流程。已安装开发版的机器不能用首次安装器覆盖；旧 v0.1 UI 更新工具仍见 [增量安装说明](docs/INSTALL.md)。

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

不分发 Sony 系统镜像、Apple 原版图标/字体/固件、厂商驱动、歌曲、视频、二维码会话、Cookie、配对密钥和设备日志。nano 风格保留程序绘制的后备界面，原版素材需要使用者自行提供；外观可能与私人开发版不同。本项目与 Sony、Apple、网易和哔哩哔哩无隶属关系。

网易云右上角的输出快捷菜单支持 3.5 mm、4.4 mm 平衡、Sony 蓝牙及热点 + 蓝牙耳机；切换会保留当前歌曲和进度并自动续播，暂停状态也会保留。验证范围见 [音频输出说明](docs/AUDIO_OUTPUT.md)。
