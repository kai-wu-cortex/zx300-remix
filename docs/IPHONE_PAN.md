# iPhone 蓝牙个人热点

ZX300 Remix 使用一个系统级 PANU/BNEP 连接；网易云和 wiliwili 共用同一手机、地址、DNS 与自动重连服务，不需要分别配对。

## 手机与播放器操作

1. 在 iPhone 打开“设置 → 个人热点 → 允许其他人加入”，确保蜂窝数据可用。
2. 进入“设置 → 蓝牙”，保持这个页面亮屏直到配对完成。
3. 在播放器的网易云“设置 → 蓝牙联网”或 wiliwili 联网弹窗选择“扫描手机”，选择自己的 iPhone。
4. 在 iPhone 确认来自 **ZX300 Remix** 的配对请求。等待联网后再搜索、播放。已保存的配对可从“连接已保存手机”复用。

Apple 的说明：[通过蓝牙连接个人热点](https://support.apple.com/en-gb/111785)。手机资费须支持个人热点。本实现不使用 Apple 账号或 Instant Hotspot。

## 实现

- 首次连接先完成所选手机的 Classic Bluetooth bonding，再查询 NAP SDP；存在配对密钥时直接查询服务，不重做配对。
- 声明真实 PANU 服务、Networking/LAN 设备类别、IPv4/ARP 与服务级安全要求；BNEP 保持 LEVEL_2，不冒充 Apple 设备或音频设备。
- 配对失败结束本次连接，避免不断弹出手机配对提示；普通链路故障仍沿用原来的退避重连。
- DHCP 提供地址、子网、网关和 DNS，没有硬编码安卓或 iPhone 网段。
- 配对密钥继续只保存在播放器的私有状态目录；日志只记录状态码，不记录密钥。
- 网易云在共享网络从离线变为连通时刷新账号。手动选手机后连接成功会返回连接页；不再停留在选择列表。不会打断登录验证或抢占正在读取的离线缓存。
- wiliwili 的连接等待上限调整为 150 秒，留出首次配对及 DHCP 时间；只有 HTTPS 检查成功才进入在线界面。

## 验证记录（2026-12-07）

已在连接的 ZX300A 上备份并更新网络客户端、连接脚本、Sony 内嵌 UI。iPhone 已被扫描到，并由用户确认 wiliwili 联网成功。更新后运行中的客户端散列与新构建一致，保存的配对认证返回成功，BNEP 建立成功，DHCP 获得 `172.20.10.0/28` 网络地址。B 站 HTTPS 返回 200 且证书验证成功；网易云 HTTPS 和账号请求成功，已有登录仍有效。

新建配对的“先 bonding 后 SDP”分支通过模拟事件测试；本次实际连接复用了测试过程中已建立的密钥，不能当作清空双方配对后的完整首配验收。iPhone 型号和 iOS 版本未收集，不声明所有版本都兼容。长期锁屏待机、跨重启和热点关闭/恢复仍需持续验证。

自动化检查：固定 BTstack 的 PANU SDP 记录、NAP 协议描述解析和截断输入；首次配对/复用密钥/拒绝配对；服务退避和停止；两套联网 UI 与离线缓存行为。ARM 构建启用 `-Wall -Wextra -Werror`，协议测试启用 ASan/UBSan。

```sh
ZX300_BTSTACK=/path/to/pinned/btstack python3 -m unittest discover -s tests -p 'test_pan_*.py' -v
```

构建可指定 `ZX300_BTSTACK` 和 `ZX300_PAN_OUT`，仍强制校验依赖提交。v0.3.1-preview.1 的核心包及 Mac/Windows 安装器已锁定本次更新。旧版 Release 不包含此更新；首次安装器不会覆盖已安装的 Remix。

本次设备备份在 `/system/vendor/rockbox-zx300/before-iphone-pan-v1`。回退需先暂停 PAN 服务，再还原该目录的 `client`、`service.sh` 和 `sony-cloud-body.js` 到原路径，并重新载入 UI；不删除账号或配对密钥。不要在 PAN 客户端运行时覆盖原可执行文件。
