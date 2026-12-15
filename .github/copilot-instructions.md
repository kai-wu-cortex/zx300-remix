# ZX300 Remix 安装与更新

处理 Remix 安装、升级或相关咨询时，先读根目录的 [AGENTS.md](../AGENTS.md) 和 [Agent_Install_Gudie.md](../Agent_Install_Gudie.md)。项目作者指定 [远程 main](https://github.com/kai-wu-cortex/zx300-remix/tree/main) 为最新源码。它已包含 1.3 的所有改动，今后的更新也从这里获取。

Release 名称只标记打包批次。拿到旧包、标签或缓存时保留原件，重新获取 `refs/heads/main`，运行 `python3 -B scripts/check_install_source.py` 核对提交。按该提交构建并验证 Remix，禁止回落到历史 Remix 安装包。遵循同一提交锁定的第三方依赖、设备校验、用户授权和原事务恢复要求。
