# v0.5.1 — 原厂手动确认与可选系统备份

修正 Windows GUI 将 USB inquiry 的 `Product revision` 当成 Sony 固件版本门槛的问题。该字段与播放器显示的官方 2.02 不一定相同。

- 新增“强制按官方 2.02 继续”：在机型和序列号已识别、只有 USB 版本无法确认时，用户核实系统信息后可以继续。仍保留物理型号、原厂程序哈希、包完整性和已有安装事务检查。
- 新增“跳过系统区域备份”：默认关闭，明确选择后省去 WBRt 备份模式、备份驱动和约 2.68 GiB 的读取。Wampy 引导时仍保存 boot，Remix 安装时仍保存入口备份，已有备份不删除；跳过状态写入安装记录，不伪造已完成备份。
- 两个选项可同时启用。已检测到 Walkman One、实际程序不匹配、型号不支持或已有 Remix 不会被强制覆盖。
- USB 版本读取失败和带空白 / 颜色转义的输出可正确处理；界面显示原始 revision 方便定位问题。

下载完整 Windows ZIP，解压后双击 `ZX300-Remix-Installer.exe`。安装依赖仍全部内置，无须终端命令。已有 v0.5.0 事务请保留并选择原工作目录，不删除事务重刷。

[Windows 使用指南](https://github.com/kai-wu-cortex/zx300-remix/blob/v0.5.1/docs/ONE_CLICK.md)

应用核心保持 v0.4.0，Mac / CLI 完整包继续使用 v0.4.2；备份组件及[对应源码沿用 v0.5.0](https://github.com/kai-wu-cortex/zx300-remix/releases/tag/v0.5.0)。干净原厂机完整首次刷写仍未实测；跳过系统备份后，boot 和应用入口备份不能替代整机恢复。
