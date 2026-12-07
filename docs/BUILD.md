# 构建和第三方依赖

## 可独立复现的部分

Python 3.10+、Git：

```sh
python3 scripts/fetch_sources.py astrapod
python3 scripts/fetch_sources.py wiliwili
python3 scripts/package_ui.py
python3 -m unittest discover -s installer/tests -v
```

fetch 脚本只写 sources，拒绝覆盖已有目录，按 upstream.lock.json 中的提交下载；应用前检查 patch SHA256。wiliwili 子模块使用父提交锁定的版本，并对被修改的四个工程再次比对提交。

AstraPod 的基线是 c3b1be7，补丁包含之后引入的歌词、界面和 ZX300 适配，不依赖私人 Git 分支。发布检查实际应用到原始归档后比对了新增文件。未包含模拟器的 Sony 外壳图片；运行模拟器时使用 `--nobackground`。关于页 about_art.h 是上游程序生成的 AstraPod 标识，不是 Apple 固件素材，来源见 resources/astrapod/about-art-provenance.txt。

## ARM 工程布局

历史工具使用 Linux（已在 Docker/Colima 环境编译），并约定：

| 路径 | 内容 |
| --- | --- |
| `/opt/zx300-toolchain` | arm-linux-gnueabihf 编译器包装、glibc 2.23 兼容头/库、ALSA 1.0.19 静态库 |
| `/opt/wiliwili-sysroot` | wiliwili 独立 ARM Linux 用户态依赖，不覆盖 Sony 系统 libc |
| `build/pan-r22` | BTstack、cJSON、mbedTLS、curl 及交叉构建产物 |
| `sources/astrapod` | 已应用 consolidated patch 的源码 |
| `sources/wiliwili` | 已应用四个 patch 的源码及递归子模块 |

`tools/prepare_arm.sh` 需要提前准备对应 libc deb、ALSA 源码和 ARM kernel UAPI 头。`tools/build_astrapod.sh` / `build_astrapod_simulator.sh` 分别生成实机/模拟器版本。主题、完整 PBF 字库和 codec 资源要跟对应上游版本一起构建，不要用裁剪测试字库作为完整音乐库字库。

蓝牙/HTTPS 精确版本与下载哈希见 `tools/pan/dependencies.json`。按顺序准备依赖，执行 build_pan_client.sh、build_pan_https.sh、build_cloud_music.sh；native cloud 服务见 build_native_cloud.sh。未经用户配对，不应写入默认手机地址。每台设备生成自己的随机种子和配对状态。

wiliwili 在建立 sysroot 后使用 tools/wiliwili-zx300/configure.sh，再 `cmake --build`。历史 ARM 依赖归档版本与 SHA256 见 wiliwili-dependencies.json；该清单是可追溯记录，**不等于当前已经有完整下载器/容器一键构建**。bundle_runtime.py 收集所需库和许可。不要把宿主架构库或 Sony 驱动复制进去。

最新显示包装程序必须指向 `libzx300_display_r7.so`，不能用旧的 r3/r5 库名搭配新 controller。build-display.sh 已明确这个编译宏。

## 厂商依赖和首次安装缺口

Sony 的 libMali_linux.so、音频服务、平台插件和设备接口从用户自己的兼容设备获取/调用，不由本仓库分发。原生服务地址和结构版本有严格限制，修改型号检查不能获得其他固件兼容性。

完整首次安装还需要对 Wampy 启动包装、Sony HgrmMediaPlayerApp.appcfg、Qt 平台插件版本、显示库、PAN 服务、完整 AstraPod 资源及 wiliwili 独立 runtime 做统一预检和干净设备闭环。当前只提供维护现有安装的 UI updater。公开工具绝不会自动清空 data、写入 bootloader 或安装别人设备的账户数据库。

## 对外发布二进制前

必须确认每个静态/动态依赖的许可，并满足 GPL/LGPL 相应源码及重链接义务；不是在压缩包里放一个 LICENSE 文件就足够。BTstack 限非商业用途。不要把开发机整个 sysroot、原厂 firmware、原版 Apple 图标或缓存音乐直接打包。当前 Releases 只含源码和原创 UI 更新文本，避免冒充已完成这一工作。
