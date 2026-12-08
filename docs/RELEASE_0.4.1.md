# ZX300 Remix v0.4.1：原厂安装流程修订

本次为正式安装器与文档修订版，纠正 v0.4.0 把 Walkman One 写成必需前提的问题。**原厂 ZX300 → Wampy v1.14.1 → 开启 ADB 并正常重启 → ZX300 Remix** 才是默认流程。Wampy 的 [v1.14.1 官方支持表](https://github.com/unknown321/wampy/blob/v1.14.1/README.md#device-support)明确支持原厂 ZX300。

## 修订内容

- README、完整安装说明、Windows/Mac 指南和 Agent 指南统一采用原厂路线，命令默认示例为 `prepare --base stock`。
- 写明 Wampy Windows EXE 的 NW-ZX300 / Walkman One = No 选择、两次重启、HOLD 启动 Wampy、开启 ADB 后再次正常重启。
- Mac 安装器去掉“必须 Walkman One”的错误提示；仍需事先安装对应 Wampy v1.14.1 并开启 root ADB。
- Windows 包内 Python/ADB 可用于原厂路线的分阶段安装。现有 `Install-Walkman-One.cmd` 只用于已有 Walkman One 的可选自动引导；未增加原厂自动刷 Wampy 功能，也不移除 CFW/固件匹配保护。
- 原厂路线回退不要求 StockRevert；只有此前安装 Walkman One 的用户才需要对应的 StockRevert。

## 下载与使用

| 附件 | 用途 |
| --- | --- |
| `zx300-remix-windows-x64-0.4.1.zip` | Windows 内置环境及新版指南；原厂用户按 [Windows 流程](ONE_CLICK.md)操作 |
| `zx300-remix-macos-universal-0.4.1.zip` | 修正前提提示的 Mac 图形安装器；macOS 13+，Intel/Apple Silicon |
| `zx300-remix-tools-0.4.1.zip` | CLI 工具及新版安装指南 |
| `zx300-remix-core-0.4.0.zip` | 复用上一版核心包，字节及 SHA256 不变；也附在本次 Release |
| `zx300-remix-corresponding-source-0.4.1.tar.gz` | 对应源码与原核心的重链接资料 |
| `SHA256SUMS`、`VALIDATION.json` | 发布附件校验值和本次验证记录 |

核心包 SHA256：`5de67fafc6a35d1f54d2e037682b167c669b5ac955cc32c321a3ec986203a1bd`。安装器仍锁定原来的 v0.4.0 core URL 和摘要，不会因为文档版本变化更换播放器运行程序。

先读 [完整安装说明](FIRST_INSTALL.md)或 [Agent 安装指南](../Agent_Install_Gudie.md)。已有 Wampy/ADB 的设备不必重复安装 Wampy；已有 Remix 不使用首次安装器覆盖。v0.4.0 历史下载附件不静默改写。

## 验证边界

此更新修正文档与安装器提示，没有重新刷写设备，也没有完成干净原厂安装的端到端硬件验证。Remix 仍检查实际机型、厂商接口、Wampy 哈希和备份条件。Wampy 支持原厂 ZX300 不等于本项目已在所有原厂固件完成实测。

偶发 Sony 界面退出/重启未在本版修复；4.4 mm 听音与长期稳定 60 FPS 等限制仍见 [v0.4.0 说明](RELEASE_0.4.0.md)。Mac App 仍为 ad-hoc 签名，未做 Developer ID 签名和 Apple 公证。
