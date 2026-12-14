# 首次安装 Remix 1.2 本地候选版

**1.2 尚未公开发布或完成真机验收。请勿下载 v1.1 附件进行原厂首装。** 1.2 修复了临时目录检查，仍需验证完整引导。若播放器显示 WALKMAN 更新条，请保持连接，参见[原电脑管理员只读检查](UPDATE_STALLED.md)。不能用新包接续未完成的旧事务，勿删除记录。

**仅限 Sony 2.02 的 NW-ZX300A。标准 NW-ZX300（包括 64 GB 版）不支持。** 从未改装的原厂机无需另刷 Walkman One 或 Wampy，也无需提前开启 ADB、提供 `stock-verification.json` 或准备 SD 卡。Windows 必须能在引导重启后识别 ADB 接口。

1. 按 [Windows 指南](UNIFIED_WINDOWS.md) 核对本地 `ZX300-Remix-1.2-Sony-Windows.exe` 和同批 `SHA256SUMS.txt`。先备份个人文件，电量至少 50%，停止播放。
2. 只连接目标播放器。选择**内部存储**并**开启** USB 大容量存储，等待 WALKMAN 盘出现。根目录已有的普通文件 `userdata.tar.gz` 会原样保留，缺少 `DevIcon.fil` 无需补建。
3. 阅读[首装步骤和异常处理](FACTORY_WINDOWS.md)，双击 EXE，按提示备份和安装。Sony 窗口完成后，保留 USB 连接，等待 Remix 助手最终核验。

首装预检遇到 WinError 21 或设备盘映射暂不可用时，让助手自动重试。若 Sony 报 `0x80045214`，只退出报错的 Sony 窗口，保留助手等待回执。WALKMAN 显示更新进度条时，不要操作播放器、拔线或重启。

已验收的便携版 0.5.8、1.0.0、1.1.0 和 1.1.1 可升级，1.2.0 可同版重装。装过或通过本项目恢复过原厂的设备请按[升级与重装指南](UNIFIED_WINDOWS.md)核对记录，不走新机首装。

<details>
<summary>旧分阶段流程资料，仅供核对已有事务，禁止用于新安装</summary>

下文记录历史的 Windows GUI 0.5.7、分阶段工具 0.5.7 和核心包 0.4.0。历史发布已撤下。以下机型列表、备份格式、步骤和命令仅描述旧版本，不适用于 1.2。请勿据此下载或运行旧版工具。

## 旧版支持边界

默认路线：**备份 → 原厂 Sony 系统 → Wampy v1.14.1（stock / NW-ZX300）→ 开启 ADB 并重启 → ZX300 Remix**。Walkman One 不是前提，原厂用户不需要为 Remix 刷第三方基础固件。Wampy v1.14.1 的[官方支持表](https://github.com/unknown321/wampy/blob/v1.14.1/README.md#device-support)明确列出 ZX300 支持 Stock 与 WalkmanOne；已有 Walkman One 的用户见[可选路线](WALKMAN_ONE.md)。

- 接受 ZX300A `0x23000004`、ZX300 `0x23000006` / `0x23000007` 的物理型号 ID。
- 原厂基线按 Sony 2.02 + Wampy **v1.14.1** 准备。Walkman One 用户选择对应引导包；不需要为了 Remix 特意先装 Walkman One。
- 型号通过后仍检查 Qt 平台插件、Sony 音频/蓝牙库、蓝牙服务文件、Wampy 执行文件的固定哈希。修改版、较新的 Wampy 或不匹配的 Walkman One 会停止，不提供跳过检查开关。
- 已有开发版 Remix 的设备不能覆盖运行本首次安装器。
- 已验证：完整离线包组装、运行库逐文件一致性、ARM 组件编译、安装/失败恢复/回退的隔离文件系统测试、当前开发机只读检查。**通用安装器尚未完成干净原厂首装闭环；两种标准 ZX300 型号和不同 Walkman One 配置也未逐一实测。** 独立 EXE 预览版在一台绑定 ZX300A 上完成了恢复原厂后的首装与文件核验，但有额外重启，不能据此宣称本路线已通过。 先由具备恢复条件的测试者验证，不能宣传为所有原厂机已验证可用。

## 1. 准备完整离线包

推荐首次引导使用 Windows；后续 Remix 安装支持 Windows/macOS/Linux。CLI 使用 Python 3.10+ 和 ADB；Windows 发布包内置二者，按 [Windows 原厂安装流程](ONE_CLICK.md)使用，无需另装或配置 PATH。Mac App 同样内置运行环境，但须先在 Windows/Linux 完成 Wampy 引导。播放器按完整包实际空间需求检查（当前 `/contents` > 1.584 GiB、`/system` > 91 MiB），电脑空间按所选路线计算，保持可靠供电。

当时的完整离线 ZIP 包含校验表和下列工具。

```sh
python3 installer/first_install.py prepare --base stock --out prepared
```

已经使用 Walkman One 的设备改用 `--base walkman-one`。不要把 stock 和 Walkman One 的引导/卸载包混用。

prepare 只校验、复制内置的 Wampy 安装/卸载文件与完整应用包。ARM 运行库由发布构建提前组装，安装时不下载 deb，也不运行 deb 安装脚本。得到 `prepared/zx300-remix-full.zip` 后，后续安装无需联网下载组件。保留整个 prepared 文件夹及校验表。安装包缺文件或校验失败时立即停止，不会悄悄联网补齐。GitHub Source code ZIP 不含这些依赖。

公开 core 包包含完整原生服务、Sony 网易云界面、PAN、AstraPod、字库、wiliwili 程序和资源。Ubuntu 运行库已随平台安装包内置，Sony 驱动仍使用自己设备上的版本。没有预填任何用户账号或手机地址。

## 2. 原厂状态先备份

**CLI 路线在刷 Wampy/Walkman One 前完成这一步。Windows GUI 默认备份，也可明确选择“跳过系统区域备份”，详见 [图形向导](ONE_CLICK.md)。第二阶段的 Remix 备份不能替代原厂分区备份。**

按 [Wampy 官方备份说明](https://github.com/unknown321/wampy/blob/master/BACKUP.md)，使用 [WBRt](https://github.com/unknown321/wbrt)（Windows）或其指向的 MediaTek 备份工具，保存自己设备的完整备份并执行工具提供的验证。把备份复制到电脑和另一存储位置；同时备份内部存储中的音乐文件。

Windows v0.5.7 GUI 已整合 MediaTek 备份驱动和 WBRt 只读备份，实体按键进入备份模式仍需用户操作。其 2,885,156,864 字节系统区域备份不是完整音乐库，也不等于已实测可恢复。CLI 路线仍按上游工具另行备份，不会从另一台机器复制 NVP、序列号或校准数据。

## 3. 安装固定版本 Wampy

阅读 [上游安装说明](https://github.com/unknown321/wampy/blob/master/INSTALL.md)，使用 prepared 中的 v1.14.1 文件：

- Windows：内部存储卷名保持 `WALKMAN`，开启 USB 大容量存储。运行 prepared 中的 Wampy EXE，选择 **NW-ZX300**；在 “Do you have Walkman One installed?” 页面，原厂系统选 **No**，确实已安装 Walkman One 才选 Yes。按安装器提示完成，中途会重启两次。
- Linux/SCSI 路径：原厂选择 `nw-zx300.tar.gz`，已有 Walkman One 才选 `walkmanOne.tar.gz`。UPG 放在内部存储根目录，按上游对应机型流程触发安装；仅复制文件不会完成安装。
- macOS 用户可在 Windows 完成此阶段，再回 macOS 运行第二阶段。

本项目原样附带上游 Wampy 引导包，不包含其他播放器的 Sony 系统镜像；上述引导由上游安装器执行，会修改引导环境，其风险和恢复流程以该上游说明为准。

安装完成、Sony 数据库创建结束后，拨动 HOLD 开关打开 Wampy，再解除 HOLD。在 Wampy 的 `Settings → Misc → Debug → Start ADB daemon (next boot)` 打开 ADB，正常重启，USB 连接且关闭大容量存储。运行 `adb devices`，显式填写播放器序列号，避免操作同时连接的手机。

仅限已有 Walkman One 的用户：兼容和返回原厂说明见 [官方 ZX300 页面](https://www.mrwalkman.com/p/walkman-one-zx300series.html)。不要拿其他机型或其他 CFW 的 StockRevert 混刷。

## 4. 检查并安装完整 Remix

```sh
python3 installer/first_install.py --serial YOUR_ADB_SERIAL doctor
python3 installer/first_install.py --serial YOUR_ADB_SERIAL install prepared/zx300-remix-full.zip --backup-dir backups/my-zx300
```

第二条默认只读检查。关闭播放并退出接管屏幕的应用后，执行：

```sh
python3 installer/first_install.py --serial YOUR_ADB_SERIAL install prepared/zx300-remix-full.zip --backup-dir backups/my-zx300 --apply
```

备份目录必须全新。安装器会：

1. 校验型号、厂商接口哈希、Wampy、只读挂载、音频空闲和空间；拒绝已有移植环境。
2. 将原 Wampy 启动文件和 Sony 启动配置保存到电脑，并与播放器校验一致。
3. 在播放器 `ZX300-Remix-Backups/<事务编号>` 再保存原文件，记录安装收据。
4. 校验上传包后写入本项目限定路径；所有组件验证后才切换启动入口；恢复 system 只读。
5. 保留备份，提示正常重启。不会自动重启、格式化、写入 boot/NVP 分区或自动播放音乐。

重启默认进入 Sony；等约 40 秒让服务启动后，从 Sony 首页打开网易云、wiliwili。AstraPod 的入口为四秒内短按音量 `＋、－、＋、－`，重复操作退出；这不是同时长按组合键。首次蓝牙连接必须自己选择手机并确认配对；安卓开启蓝牙网络共享。网易云/B站账号需要自己登录。

```sh
python3 installer/first_install.py --serial YOUR_ADB_SERIAL verify
```

verify 检查安装标记、后台服务及 Sony 显示库，不代表耳机实听、视频帧率、账号登录全部通过。首次验收还要人工确认 Sony 两页首页、网易云登录/搜索/歌词/切歌与耳机音量、PAN 重连、wiliwili 触控/缓存/全屏、锁屏唤醒、退出返回 Sony。60 FPS 仍是目标，不是保证。

## 5. 禁用和回退

紧急禁用：在内部存储根目录创建空文件 `ZX300_REMIX_DISABLE`，正常重启；本项目 launcher 和 Sony 显示预加载将跳过，保留原 Wampy/Sony 启动链。移除标记后可再启用。该标记只有存储正常挂载、启动链尚可运行时有效，不替代原厂备份。

回退 Remix（先退出应用、停止音频）：

```sh
python3 installer/first_install.py --serial YOUR_ADB_SERIAL rollback --backup-dir backups/my-zx300
python3 installer/first_install.py --serial YOUR_ADB_SERIAL rollback --backup-dir backups/my-zx300 --apply
```

备份绑定设备及事务 ID，校验电脑与设备备份后才允许恢复。回退恢复 **安装 Remix 前的 Wampy/Sony 配置**，删除本项目程序目录，保留账号、蓝牙配对、歌曲/视频缓存及备份。正常重启后生效。回退记录保留，重新首次安装会拒绝覆盖这些记录；后续重装应先核对状态，不要手工删掉不明数据。

Windows v0.5.7 已提供 [卸载恢复原厂向导](UNINSTALL.md)，整合 Remix 归档和匹配的 Wampy 卸载；无需先单独回退。高级 CLI 要进一步回到原厂：先完成上述回退，再按上游流程使用 prepared 中匹配的 Wampy uninstaller；若此前安装 Walkman One，再按其官方顺序使用匹配的 StockRevert。不要把“回退 Remix”当成已恢复所有原厂分区。

安装中断：普通命令失败会恢复入口并保留事务。断电/USB 拔出无法保证所有文件原子提交；内核文件锁会自动释放，原文件、prepared 记录及电脑备份保留。恢复 ADB 后不要重复 install。v0.5.7 对写入前退出提供严格预检的 `resume-install`，原事务和暂存保留；部分写入仍先核对回退条件，详见 [Windows 续装说明](ONE_CLICK.md#v056windows-crlf-失败续装)。设备无法启动/无法进入 ADB 时，按已准备的 WBRt/上游恢复流程恢复自己的备份。

## 内容差异

公开版不包含提取的 Apple 固件、原版字体/图标、Sony 镜像、个人媒体、Cookie 或配对密钥。nano/Classic 使用程序绘制的后备图形和 Noto 字体替代；部分字形尺寸和私人开发版不同。全部应用入口与服务一并安装，未验证的音频路由/接口组合仍按实验状态对待。

</details>
