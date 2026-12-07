# 当前模块图与状态

```mermaid
flowchart TD
  Boot[现有 Wampy 启动入口] --> Launcher[项目 launcher]
  Launcher --> Sony[Sony 原生界面 + 原创 QML]
  Sony --> Cloud[网易云前端]
  Cloud --> API[cloud-music 协议/登录/缓存]
  Cloud --> Player[cloud-player 音频服务]
  Sony --> Controller[wiliwili controller]
  Controller --> Wili[wiliwili / MPV / 独立 ARM runtime]
  Launcher --> Astra[AstraPod hosted port]
  API --> PAN[安卓 Bluetooth PAN]
  Controller --> PAN
  PAN --> Phone[用户自己配对的安卓手机]
```

## 图形与触控

物理屏幕 480×800。Sony 使用自身 Qt；加入的 QML 层是原创代码，通过有版本检查的暂态调度加载。Sony 模块保留当前项与手势状态，滑动中减少对象树扫描。CoverFlow 控制可见 delegate 数量、按实际时间推进动画，避免连续重启惯性。

wiliwili 使用 borealis/SDL：portrait 逻辑 720×1200，landscape 1200×720；渲染坐标和触控逆变换配套。全屏退出恢复下层页面尺寸，防止评论页因不可见时重排而塌缩。MT 触控和惯性累计位移保持一致，避免每个事件重置原点。源码补丁包含 r15 及其之前的触屏、硬件按键、锁屏和显示生命周期修复。

## 网络与账户

只接收用户自己手机提供的 PAN 服务。射频交接、扫描和重连由独立服务负责；扫描结束恢复已有网络意图。已配对/已保存候选不能伪装成这次扫描新发现的设备。账号登录、验证和 Cookie 由使用者自己完成，仓库不提供共享账号。

## 已有开发机结果与发布验证的区别

既有开发设备已验证核心界面、触摸、串流、联网和离线缓存等路径。后续 QML 改动、旧 Qt、蓝牙带宽与特定视频仍可能引入长帧；没有全局稳定 60 FPS 的结论。

本次发布新增的是独立源码导出、可核验补丁、UI ZIP 与受限安装工具。它们的验证结果单独记录在 VALIDATION.md，不把历史开发机测试写成干净设备首次安装成功。

## 当前限制

- 只验证指定 ZX300A + 当前插件和服务哈希。
- 初始固件/解锁和完整首次安装未产品化。
- 原版 Apple 素材未分发，nano 风格可回退为程序绘制。
- USB/蓝牙 PCM 多种模式需要原生服务配合，不能声称所有方向都完成端到端测试。
- 视频音频的电气/听感测试、长时间待机耗电、所有功率状态和耳机组合仍需扩大验证。
- 蓝牙 PAN 控制器与耳机可能竞争同一射频资源。
