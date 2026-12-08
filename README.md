# zx300-remix

Sony Walkman ZX300 系列的社区适配工程：保留 Sony 原生界面，加入网易云音乐、手机蓝牙网络共享、wiliwili，以及可切换的 AstraPod / Rockbox 播放体验。

**Windows v0.5.7 图形化离线安装向导**：双击 EXE，在界面内完成固件识别、系统区域备份、Wampy、自动开启 ADB、Remix 安装与回退。检测到 Walkman One 会提示先恢复原厂；USB 版本无法确认时可手动确认官方 2.02，另可选择跳过耗时的系统区域备份。支持 ADB 与大容量存储同时可见及已有 Remix 检查；保留 v0.5.3 的“卸载恢复原厂”向导，归档数据后执行匹配的 Wampy 卸载包。原有 Walkman One 仍需 StockRevert，通用覆盖重装尚不支持。保留官方 2.02 双哈希识别、完整组件检查及回退预检；保留 ADB 空行解析修复和未通过核验返回退出码 2。保留 Windows LF 脚本和原目录核验续装；本版合入 PR #1，在替换系统文件前正常停止并核验 Wampy 退出，避免旧执行文件被占用导致只读挂载失败。Windows、Mac / CLI 发布包统一为 v0.5.7，应用核心均为 v0.4.0。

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

希望让 Codex、Claude Code、Cursor 等 Agent 协助安装？请把根目录的 [Agent_Install_Gudie.md](Agent_Install_Gudie.md) 交给它。指南包含可复制的提示词、Windows/Mac/CLI 路线判断、下载校验、备份、安装验证和断线回退；需要本机 USB 访问能力；系统区域备份可按 GUI 明确选项跳过，机型、哈希和上游引导条件仍须满足。

最新源码增加 [iPhone 蓝牙个人热点适配](docs/IPHONE_PAN.md)，已在开发设备验证 DHCP、B 站与网易云 HTTPS 和账号读取。v0.4.0 安装包已纳入此更新；不同 iOS 版本及长期待机仍需验证。

新增 [macOS 图形化安装器](docs/MACOS.md)：内置 Python/ADB，支持 Apple Silicon 与 Intel，提供设备检查、离线包校验、备份、安装、重启验证和恢复界面。**目前要求已完成 Wampy 引导并开启 root ADB；原厂系统即可，不要求 Walkman One；Mac 版尚不能从无 Wampy/ADB 的 USB 大容量存储状态完成首次引导。**

[Windows 图形化安装器](docs/ONE_CLICK.md)：下载 [v0.5.7 Windows x64 ZIP](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.7)，完整解压后双击 **ZX300-Remix-Installer.exe**。Python、ADB、备份与驱动组件、Wampy 和 ARM 运行库均已内置，无须敲命令。保留默认备份时，按界面提示操作实体键进入备份模式。

Windows 普通用户使用上面的向导。以下命令为高级 CLI / Mac 的分阶段流程。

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

不分发 Sony 系统镜像、Apple 原版图标/字体/固件、厂商驱动、歌曲、视频、二维码会话、Cookie、配对密钥和设备日志。nano 风格保留程序绘制的后备界面，原版素材需要使用者自行提供；外观可能与私人开发版不同。本项目与 Sony、Apple、网易和哔哩哔哩无隶属关系。

网易云右上角的输出快捷菜单支持 3.5 mm、4.4 mm 平衡、Sony 蓝牙及热点 + 蓝牙耳机；切换会保留当前歌曲和进度并自动续播，暂停状态也会保留。验证范围见 [音频输出说明](docs/AUDIO_OUTPUT.md)。
