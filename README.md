# zx300-remix

Sony Walkman ZX300 系列的社区适配工程：保留 Sony 原生界面，加入网易云音乐、安卓蓝牙网络共享、wiliwili，以及可切换的 AstraPod / Rockbox 播放体验。

**当前发布是开发预览：源码 + 已移植 ZX300A 的 UI 增量安装工具，不是原厂裸机的一键刷机固件。** 不解锁设备，不写 boot/system 分区镜像，不包含 Sony 或 Apple 固件。仅验证过型号 ID `0x23000004` 的 ZX300A；不能据此认为全部 ZX300/ZX300A 固件兼容。

## 已整理的功能

| 模块 | 当前内容 |
| --- | --- |
| Sony 原生界面 | 首页网易云 / wiliwili 入口；横向分页、列表惯性、CoverFlow 与绘制节奏优化 |
| 网易云音乐 | 搜索、二维码登录与会话保存、收藏、歌词、串流播放、上一首/下一首、硬件音量、离线缓存与清理 |
| 蓝牙 PAN | 安卓手机网络共享、选择手机、配对、重连与保活；扫描与已保存设备分开处理 |
| wiliwili | ZX300 触控与惯性、顶部 Tab、硬件键、缓存离线播放、全屏横屏、约 1/3 屏幕的视频预览和大号全屏按钮 |
| AstraPod | Rockbox hosted port，ZX300 音频/触屏/GPU 适配、Classic / Apple Music / nano 风格、歌词和封面交互 |

60 FPS 是优化目标，并非全界面保证。蓝牙吞吐、视频软解码和图片加载仍会影响帧时间。PCM 所有收发组合、不同耳机/蓝牙设备以及长时间待机并未全部验证。手机扫描可能发现不了当前不可发现的设备；已保存设备可直接重连。

## 给使用者

全新原厂设备暂时不能直接安装这个预览包。已有本项目 r15 运行环境、root ADB 和匹配 Sony 平台插件的设备，可以使用 **UI 更新包**；安装器会严格检查运行组件 SHA256，不匹配就停止。

从 GitHub Releases 下载 `zx300-remix-tools-0.1.0-preview.1.zip` 与 `zx300-remix-ui-0.1.0-preview.1.zip`，对照 `SHA256SUMS` 校验。解压工具包，电脑安装 Python 3.10+、Android platform-tools，开启播放器 ADB 并关闭 USB 大容量存储：

```sh
python3 installer/remix.py --serial YOUR_ADB_SERIAL doctor
python3 installer/remix.py --serial YOUR_ADB_SERIAL install /path/to/zx300-remix-ui-0.1.0-preview.1.zip
```

第二条默认只检查，不写入。退出 wiliwili/AstraPod 并停止音频后，正式安装：

```sh
python3 installer/remix.py --serial YOUR_ADB_SERIAL install /path/to/zx300-remix-ui-0.1.0-preview.1.zip --apply
```

安装器逐文件校验、先完整备份、原子替换，恢复 `/system` 只读并重启本项目 launcher。备份在播放器 `/data/zx300-remix-backups/`，成功后显示 ID：

```sh
python3 installer/remix.py --serial YOUR_ADB_SERIAL rollback BACKUP_ID
python3 installer/remix.py --serial YOUR_ADB_SERIAL rollback BACKUP_ID --apply
```

回退也会备份当前版本。不会删除音乐、缓存、账号和配对记录，也不会自动重启播放器。详细边界和断电恢复见 [安装说明](docs/INSTALL.md)。

## 给开发者

- `patches/astrapod-zx300.patch`：相对锁定上游的完整当前改动，包含新增源码。
- `patches/wiliwili-zx300/`：wiliwili、borealis、SDL 和 cpr 的改动及精确版本。
- `resources/`：原创 Sony 注入界面与网易云 QML、字体和拼音数据。
- `tools/`：C/C++ 桥接、PAN、音频、显示接管、测帧与构建工具。
- `tests/`：手势、缓存、音频、账号协议与 QML 回归。
- `installer/`：独立、限定路径的增量安装/回退入口。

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
