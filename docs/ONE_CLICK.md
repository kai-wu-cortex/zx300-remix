# Walkman One 后的统一安装入口（Windows 实验版）

版本：0.2.1-bootstrap-preview.1。把原来分开的 Wampy 安装、ADB 初始化、Remix 部署、重启和启动检查串在一次电脑安装流程内。**尚未在干净 Walkman One 实机上完成全链路刷写测试；不能把下面的自动化测试结果等同于已验证可用的一键固件。**

## 使用条件

- ZX300/ZX300A 已安装适配它的 Walkman One，并可正常开机、播放；原厂备份及匹配的 StockRevert 已保存在电脑上。
- Windows 已安装 Python 3.10+（可使用 `py -3`）和 Android platform-tools（`adb` 在 PATH 内）。这版不是自带 Python/驱动的独立 EXE。
- ZX300 开启 USB 大容量存储，内部存储根目录有 MUSIC 和 CFW；不要同时连接其他 WALKMAN 或 ADB 手机。
- 停止播放，电脑预留 4 GB，播放器内部预留 2 GB，保持 USB 和可靠供电。
- USB 报告必须是 `0x23000004`、`0x23000006` 或 `0x23000007`。若某个 Walkman One 变体报告伪装的 WM1 型号，本版会拒绝，不会猜型号或提供强刷选项。恢复阶段还会再次检查实际启动参数和 Walkman One 标记。

## 运行

下载 [统一安装工具包](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.2.1-bootstrap-preview.1)，核对 SHA256SUMS 后完整解压，双击根目录的 **Install-Walkman-One.cmd**。

允许 Windows 管理员授权，提供已完成的原厂备份文件夹；安装计划列出识别到的设备和操作，确认时输入 `INSTALL`。随后无需单独运行 Wampy EXE，也不需要正常流程下进入 Wampy 菜单开启 ADB。末尾会自动重启一次以激活 Remix。

也可以先只读预检（会下载/准备电脑上的文件，但不会写播放器）：

```sh
py -3 installer/setup_walkman_one.py --stock-backup D:\MyZX300Backup
```

正式运行：

```sh
py -3 installer/setup_walkman_one.py --stock-backup D:\MyZX300Backup --apply
```

`--drive E:` 可指定内部存储；仍要通过 SCSI 型号和序列号检查。`--core PATH` 可复用已下载的 v0.2.0 core，SHA256 必须匹配。其余依赖首次联网下载，之后复用缓存。

## 程序自动做什么

1. 下载并校验固定的 core、运行库、Walkman One 配套 Wampy v1.14.1 UPG/卸载包、Rockbox SCSI 工具。
2. 检查内部卷、物理型号和 USB 序列号，拒绝已有 Remix、旧 UPG 或来源不明的 userdata 文件。
3. 传入原版 UPG 和本项目的小型外置安装脚本，读回校验并刷新磁盘写缓存，记录事务后才触发上游升级。
4. 外置脚本再次核对型号和固件哈希，保存安装前 boot 镜像；从原 UPG 中取出并校验原 Wampy 安装脚本，继续执行上游安装流程。
5. 为这次安装增加一个受随机令牌约束的启动服务，调用 Sony 的 AdbEnabler 和现有 USB ADB 配置。没有 TCP ADB，也没有自动重启循环。
6. 等待上游两次升级启动，检查同一设备的令牌及接口，把 boot 备份复制到电脑，再调用现有 Remix 安装器进行预检、双份入口备份和安装。
7. 移除临时令牌，正常重启并检查 launcher、wiliwili controller 和 Sony 显示库。耳机声音、触控、联网和帧率仍需人工验收。

boot 镜像备份不是完整原厂备份，不能代替第一个条件。程序只能确认提供的原厂备份目录非空，**无法证明其覆盖了所有分区或一定可恢复**。

Wampy 上游升级器本身不是本项目的原子事务；它的外置脚本失败处理存在局限，不能承诺失败时自动还原所有 Wampy/boot 修改。因此全链路测试前，此入口只作为实验流程提供。

## 中断与回退

保留整个 `zx300-setup` 文件夹，尤其 `setup-state.json`、`remix-backup`、`bootstrap-backup`。里面有设备标识和私有备份，不要上传 GitHub。

- 下载失败：再次运行同一入口，已校验的下载可复用。
- 升级指令已发出或结果不确定：再次运行只等待 ADB，**不会再次触发刷写**。不要删事务记录来强行重刷。
- 上传文件途中失败且尚未触发升级：程序拒绝覆盖残留文件；核对事务与文件来源后再清理，不能任意覆盖其他 UPG。
- Sony 正常启动但 ADB 超时：这是失败恢复路径，可手动在 Wampy Debug 开 ADB 并重启，再运行同一入口继续。
- Remix 写入中断：停止自动续装，按提示使用 `first_install.py rollback --backup-dir zx300-setup/remix-backup` 先检查，再加 `--apply` 回退。
- 完成后再次运行同一事务不会重复刷机。完全回到原厂仍要先回退 Remix、卸载匹配 Wampy，再按 Walkman One 的 StockRevert 说明操作。

本轮验证涵盖下载哈希、UPG 内脚本/平台插件版本、安装脚本语法、型号拒绝、可重现外置脚本包、USB 写入保护、事务恢复和模拟的 ADB 安装/重启链路；Windows SCSI 驱动、实际 recovery 执行和干净机器的完整安装尚未验证。macOS/Linux 保留 [分步骤流程](WALKMAN_ONE.md)。
