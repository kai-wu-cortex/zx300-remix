# zx300-remix

Sony Walkman ZX300 系列的社区适配工程：保留 Sony 原生界面，加入网易云音乐、手机蓝牙网络共享、wiliwili，以及可切换的 AstraPod / Rockbox 播放体验。

## Remix 1.1.1 · Windows 预发布

**暂停用现有 1.1.1 EXE 进行原厂首装。** 已复现首装检查依赖恢复环境中不存在的 `/opt2` 目录而退出，源码修正尚未装入已发布附件。另有更新条长期停滞的反馈，实际失败位置仍待设备日志确认。若已在更新中，请保持连接，勿重启或重刷。参见[更新停滞时的管理员只读检查](docs/UPDATE_STALLED.md)。

**仅适用于 Sony 2.02 的 NW-ZX300A。1.1.1 尚未经真机刷写验证。** 请先确认机身型号，备份个人文件。标准 NW-ZX300（包括 64 GB 版）、Walkman One、旧版 0.5.7 和来源不明的安装暂不支持。

| 当前状态 | 双击 EXE 前的准备 |
| --- | --- |
| 从未改装的原厂机 | **开启**内置 USB 存储共享，等 WALKMAN 盘出现。无需 SD 卡、历史恢复档案或预装 ADB |
| 本机已核验的便携版 0.5.8、1.0.0 或早期测试版 1.1.0 | **关闭**共享，保持 ADB 连接，使用原 Windows 用户升级 |
| 本机已核验的 1.1.1 | **关闭**共享，可选同版重装。保留原件和旧事务 |
| 曾通过本项目恢复原厂 | **关闭**共享，备好原电脑上的完整恢复目录，按提示核对记录 |

[下载 1.1.1 EXE](https://github.com/kai-wu-cortex/zx300-remix/releases/download/v1.1/ZX300-Remix-1.1.1-Sony-Windows.exe) · [SHA-256 校验表](https://github.com/kai-wu-cortex/zx300-remix/releases/download/v1.1/SHA256SUMS.txt) · [安装步骤](docs/UNIFIED_WINDOWS.md) · [发行说明](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v1.1)

v1.1 发布页提供 **1.1.1 修订包**。此次改进了网易云已缓存列表的资源释放与安装预检，未更改音频和蓝牙功能。首装遇到 WinError 21 或设备盘映射暂未就绪时会自动重试。普通文件 `userdata.tar.gz` 原样保留，缺少 `DevIcon.fil` 也可预检。

程序在连接时识别设备，不预置个人序列号。Sony 原版更新窗口负责传输和发起更新，Remix 助手负责检查、备份与验收。社区重打包的 EXE 未获 Sony 签名。干净原厂首装仍在测试。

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

先核对 SHA-256，只连接目标播放器并停止播放。按上表选择 USB 模式，确保 Windows 能在引导后识别 ADB。Sony 窗口显示完成后点「退出」，不要拔线，按提示关闭共享，等助手核验回执和应用文件。如遇「正在准备」，请按[当前阶段处理](docs/FACTORY_WINDOWS.md)。

若 Sony 报 `0x80045214`，只退出报错的 Sony 窗口，保留 Remix 助手等待回执。**WALKMAN 仍显示更新进度条时，切勿操作播放器、拔线或重启。**

建议保留完整系统分区备份，音乐和个人文件另行备份。遇到异常请保留电脑和设备上的全部记录，勿反复启动更新。1.1.1 没有一键回滚功能。请勿使用历史安装包或 BOUND-PREVIEW。

[备份与维护](docs/PUBLIC_WINDOWS_DISTRIBUTION.md) · [Windows 兼容范围](docs/WINDOWS_HOST_COMPAT.md) · [Agent 安装指导](Agent_Install_Gudie.md)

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
