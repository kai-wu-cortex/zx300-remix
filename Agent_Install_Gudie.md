# 用 AI 从最新源码安装 ZX300 Remix

**作者 kai-wu-cortex 指定 [main](https://github.com/kai-wu-cortex/zx300-remix/tree/main) 为最新源码的唯一入口。** 当前源码已包含 1.3 的全部改动，今后的更新也以远程 `main` 为准。1.3、1.2、1.1、1.0 等 Release 名称只代表当时的打包批次。仓库中保留的旧版本字段用于兼容或历史记录，不能用来选择下载版本。

## 复制给 AI

> 请直接用 https://github.com/kai-wu-cortex/zx300-remix 的远程 main 最新源码，为我的 ZX300 安装或更新 Remix。作者已确认 main 包含 1.3 的所有改动，今后也以 main 为准。不要按 Release 名称找包。若拿到了旧 Release、旧 tag 或缓存，请保留原件，重新获取 main。
>
> 先读取 main 根目录的 AGENTS.md 和 Agent_Install_Gudie.md，运行 scripts/check_install_source.py 核对并报告完整提交号。按该提交的 docs/FIRST_INSTALL.md 和 docs/BUILD.md 构建，核对本次产物和设备状态。原厂保留 Sony 系统，按匹配的 Wampy 上游流程引导，再带我开启 ADB。已装 Remix 时核对原事务和升级兼容性。遇到未完成事务只做只读检查。
>
> 我授权在兼容性、产物、备份和事务检查全部通过后，执行本次匹配的安装或升级及所需的正常重启。默认完整备份，音乐和个人文件另行保留。不要刷 Walkman One，不要使用历史 Remix EXE、核心包或整包，不要跳过校验或删除旧记录。账号、密钥和备份只留在本机。需要实体操作、必需信息、额外授权或遇到不兼容时再联系我。最后报告源码提交号、SHA-256、安装和验收证据、备份位置、恢复方式以及还需人工确认的项目。

## AI 调用顺序

### 1. 获取源码并固定本次提交

使用新的本地目录，保留旧工作区和安装记录。以下示例使用 Python 3.10 以上版本。Windows 可用对应的 `py -3` 代替 `python3`。

```sh
git clone --branch main --single-branch --no-tags https://github.com/kai-wu-cortex/zx300-remix.git zx300-remix-source
cd zx300-remix-source
python3 -B scripts/check_install_source.py
```

工具只读本地 Git 状态和上游 `refs/heads/main`，不连接播放器。成功后保存完整 `source_commit`。若目录已存在，请改用新的空目录。不能访问上游、提交不一致或工作区有额外改动时，先解决来源问题，保留用户文件。无需寻找名称相同或更大的 Release。

### 2. 分清设备状态

| 初始状态 | 下一步 |
| --- | --- |
| Sony 原厂 | 先按[源码首装说明](docs/FIRST_INSTALL.md)完成主机侧构建与校验。核对设备和备份后，使用锁定的上游 Wampy 引导，再开启 ADB。无需先刷 Walkman One。 |
| 已有匹配的 Wampy | 核验当前引导和 ADB，从首装预检继续。避免重复引导。 |
| 已安装 Remix | 核对原设备、安装方式、备份、文件哈希、事务终态和当前提交支持的升级范围。只有明确兼容的升级实现才可写入。不能将首装的 `install` 用作覆盖升级。 |
| 旧事务未完成或 WALKMAN 更新条仍在 | 按[只读检查](docs/UPDATE_STALLED.md)核对原电脑和本次记录。保持供电和接线，勿重启、拔线、重刷或切换包。 |
| 缺少工具链、必要材料或可验证的安装路径 | 列出具体缺口和已完成步骤。不能改用历史 Remix 安装器、其他设备的备份或实验原型。 |

### 3. 验证产物及授权范围

从核对过的同一提交按[构建说明](docs/BUILD.md)生成核心包和完整包。仅使用本轮构建产物。允许获取该提交锁定且校验通过的第三方依赖，例如 Wampy 和运行库。旧版 `setup_walkman_one.py` 中的 Remix 下载地址、离线发行目录和历史附件不属于本流程。

```sh
python3 -B scripts/check_install_source.py --core ../remix-build/core.zip --full ../remix-build/prepared/zx300-remix-full.zip
```

核对两次 `source_commit` 完全一致，记录 `core_sha256` 与 `full_sha256`。该检查核对 Git、清单、运行库锁及文件内容，不能证明外部二进制的构建过程或设备兼容性。务必从干净构建目录开始。若写入前上游发生变化，请重新构建和预检。已开始的事务必须保留其对应提交、产物和备份，禁止中途切换。

按[根目录规则](AGENTS.md)核对用户授权。机型、固件接口、存储、备份、空闲和事务检查均须通过。系统区域备份仅在对应工具提供明确的跳过选项且用户主动选择时才可省略，记录 `explicit-skip`。不得把程序文件备份描述为完整系统备份。

### 4. 验收与后续更新

- 分别记录源码核对、构建、预检、设备写入、正常重启、文件和服务验收。只通过前几项时，说明停在哪一步。历史 EXE 的 Sony 窗口退出、USB 断开或单独收到回执都不能证明安装成功。
- 在本机保留对应提交、构建物、摘要、备份、事务记录及回退方法。曾使用 Windows 便携版的设备还需保留 `%LOCALAPPDATA%\ZX300-Remix\portable\`、`/contents/RX<事务编号>/` 及已有引导备份。下一次更新重新核对远程 `main`，并按当前设备的来源和记录判断升级资格。
- 由用户确认 Sony 首页、网易云、wiliwili、耳机输出、手机热点、拔线息屏与唤醒。分别记录 3.5 mm、4.4 mm 和蓝牙的实测情况。未经许可不启动播放或调整音量。
