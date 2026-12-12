# 息屏在线播放的 CPU 与网络会话

2026-12-12 在 ZX300A 上只读采样：亮屏时 `cpu0-1` 在线，调频器为 `hotplug`；通过系统电源键事件熄屏后，背光为 0、仅 `cpu0` 在线，`cpu1/online=0`，ADB 随后断开。此时没有歌曲播放，手机也不在附近，所以这些读数证明息屏会下线第二核，**尚不能单独证明它就是在线播放断流的唯一原因**。唤醒设备需短按实体电源键；没有重新激活固件更新。

网易云和音乐+的在线下载共用 `network/cloud-music` 工作进程。PAN 管理器现在仅在该进程存在时，每秒续一次 5 秒限时的 `zx300_pan_stream` 唤醒锁。对同时满足以下条件的 ZX300 `hotplug` 接口，临时关闭调频器自动下线第二核并将 CPU1 置为在线：`cpu_num_limit=2`、原 `is_cpu_hotplug_disable=0`、相关 sysfs 均可写。下载结束、热限制变成单核或 PAN 会话退出时恢复原值；管理器异常退出由既有 watchdog 执行恢复。缺失或不匹配的接口只获得限时唤醒锁，不会强制写入 CPU 策略。

此策略覆盖同一 PAN 下载链路的 3.5 mm、4.4 mm 平衡和“热点＋蓝牙耳机（实验）”输出。Sony 原厂蓝牙耳机模式与 PAN 互斥，只能播放已缓存歌曲；CPU 调度无法让它同时联网。缓存歌曲不启动下载工作进程，不额外锁住第二核。

本机验证：`tests/test_stream_power.py` 覆盖正常获取和释放、恢复重试、不兼容调频器、已有禁用状态、单核上限；四个脚本通过 shell 语法检查。尚缺真机确认 `cpu_num_limit` 和 `is_cpu_hotplug_disable` 是否由当前固件暴露，以及手机在场时的亮屏/息屏下载速率、音频欠载、3.5/4.4/实验蓝牙听音、功耗与温度。**在这些结果取得前，本改动不能称为已解决黑屏听不了。**

内核接口参考：[MediaTek hotplug 调频器](https://android.googlesource.com/kernel/mediatek/+/android-4.4.4_r3/drivers/cpufreq/cpufreq_hotplug.c)、[Android wake lock 行为](https://android.googlesource.com/platform/development/+/8f49a98/pdk/docs/guide/power_management.jd)。它们用于确定保守的接口门禁，不能替代当前 Sony 内核的实测。
