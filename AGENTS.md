# ZX300 Remix · AI 辅助安装规则

适用于本仓库的安装、重装、升级与安装咨询。修改文档、提交代码和打包本身不授权写入播放器。

## 源码选择

项目作者 kai-wu-cortex 指定 [远程 main](https://github.com/kai-wu-cortex/zx300-remix/tree/main) 为当前和今后的最新源码。`main` 已包含 1.3 的全部改动。1.3、1.2、1.1、1.0 等 Release 名称只标识发布时的打包批次。安装或更新 Remix 直接使用最新 `main` 源码。

1. 首先读取同一提交的 [Agent_Install_Gudie.md](Agent_Install_Gudie.md) 和 [源码首装说明](docs/FIRST_INSTALL.md)。从独立的干净工作区运行 `python3 -B scripts/check_install_source.py`，核对上游 `refs/heads/main` 与本地 `HEAD`，记录完整 `source_commit`。若拿到旧标签、旧压缩包、缓存或过期克隆，保留原件并重新获取 `main`。远程不可核实时说明阻塞，不能把手头副本宣称为最新。
2. 不按 Release、`releases/latest`、旧教程、脚本内版本常量或文件名选择 Remix 代码。不要调用旧 Remix EXE、下载旧核心包或把历史 full.zip 当作本次构建输入。按同一提交锁定的 Wampy、运行库和上游源码版本与摘要获取依赖。
3. 在该提交上构建，记录实际输入及 SHA-256。源码首装在首次写入前用 `scripts/check_install_source.py --core <本次核心包> --full <本次完整包>` 复核。若上游已变动且尚未开始安装，重新获取、构建并预检。已进入事务时保持原提交、产物和备份，只按原事务核验或恢复，禁止中途换包。
4. 先只读判断原厂、已装 Wampy、已装 Remix 或未完成事务。原厂走匹配的 Wampy 引导、开启 ADB、源码安装。已有 Remix 仅走有依据的兼容升级路径，禁止套用首装。无匹配路径、缺少构建输入或校验未通过时报告具体缺口，禁止回落到历史包。
5. 用户授权后才执行相应写入及重启。保留机型、固件接口哈希、空间、供电、空闲、备份与事务检查，不伪造回执、不清除旧事务。账号、密钥和设备备份仅留在本机。报告提交号、文件摘要、验收结果、恢复依据和未测项目。
