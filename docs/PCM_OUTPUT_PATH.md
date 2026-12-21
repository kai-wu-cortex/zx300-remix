# 有线 PCM 播放路径与原厂音效边界

普通 Rust 构建采用：经校验的 Sony MP3/FLAC 解码库 → Remix 有界 PCM 缓冲及可选自有音效 → 独占 PCM4 低功耗输出 → 原厂耳放驱动。播放进程是 `cloud-player`，不能把它标成 SoundServiceFw 或硬件解码。

## 当前行为

- 普通点歌保留网易云的队列、进度、暂停和音量控制。已有完整缓存直接起播；在线有线歌曲先下载整首。分片下载仍在使用，但不等于播放未下载完成的文件。
- QML 的自动完整文件交接默认关闭。菜单中的显式交接仍要求文件完整、当前会话匹配及旧输出释放，不能同时开启两个音频所有者。
- 普通构建不传 `ZX_SONY_CATALOG_LAB` 或 QML 的 `--sony-catalog-lab`。只关闭界面自动交接不足以退出 catalog 实验；两处构建开关也必须匹配。
- 关闭实验不删除历史事务、回执或备份。已安装但不再调用的实验 helper 可保留，并继续纳入文件校验。

## ZX300 公开源码提供的依据

本轮核对的 `NW-ZX300A-linux-kernel-3.10.26.tar.gz` SHA-256 为 `16e5edbda808a6d3d53187509377779a0b6a7940aa2b0f079f35ce7f3a103e97`。归档与此前保存的摘要一致，但不能据此宣称某台设备运行内核与该源码构建逐字节一致。

| 源码位置 | 可确认的行为 | 产品约束 |
| --- | --- | --- |
| `sound/soc/codecs/cxd3778gf/cxd3778gf.c` 的 ICX startup，`cxd3778gf_control.c` 的 startup/shutdown 与 early-suspend | 正常 ALSA 生命周期增加、减少播放活动计数；息屏是否挂起 core 会检查该计数 | PCM4 本身可被内核识别为播放，不需伪造 Sony UI 状态 |
| `sound/soc/mediatek/mt8590/mt8590-lp-audio.c` | START/STOP 管理 CM4 和 deep-idle，suspend/resume 管理时钟和 SRAM | 保留现有 ULP 租约顺序、独占检查与退出恢复，不用常驻脚本反复强改省电开关 |
| 同目录 `mt8590-afe.c` 的 CM4 命令等待 | 某些 CM4 超时仅发警告，仍返回 0 | ALSA 调用成功不足以验收硬件；还要核对硬件指针和内核警告 |
| `cxd3778gf_control.c` 的 sound-effect 控件 | 保存标志并重新应用音量表和静音序列 | 该开关不是公开的 DSEE 引擎入口 |

产品实现分别位于 `tools/native-cloud/stock_codec.h`、`player.c`、`flac_player.h`、`pcm_lowpower.h`、`pcm4_mode_lease.h` 和 `wired_pcm.h`。本次不改变 PCM 格式、period/buffer、短写、暂停恢复、唤醒修复或接口检测。

## 不作出的音效承诺

PCM4 是输出通道，不会把样本自动送回上游 SoundService 音效模块。采样率标签只说明实际解码结果；192 kHz、原厂库名称或模型文件存在，都不能证明 DSEE 已生效。HX 自动推荐、独立高频重建、Z1 滤波近似仍是 [Remix 自有实验](REMIX_AUDIO_LAB.md)，不能称为已移植 Sony DSEE AI。

完整 SoundService 在线队列保持未完成，不作为普通播放的自动路径。若必须使用原厂完整音效，可使用 Sony 原厂播放已完整缓存、已入库的文件；仍须按具体机型核对可用音效。

## 验收与停止条件

1. 分别用完整 MP3、FLAC 核对固件解码事件、采样率、`cloud-player` 独占 PCM4、真实 `hw_ptr` 持续推进及 PCM0 无竞争者。
2. 验证暂停/继续、切歌、seek、退出后释放。测试结束要检查 ULP 租约及混音器恢复，不能仅看 UI 进度。
3. 拔 USB 后息屏、再亮屏，独立确认听感、无重启及无 CM4 警告。3.5 mm 的结果不能代替 4.4 mm。
4. 普通构建的未缓存歌曲应显示下载，完整后才开始 PCM 输出；尚未证明的边下边播另行开发，不写成已验收。
5. 出现 CM4 无响应、重复 underrun、输出争用或重启时停止该轮并保留证据，不循环重开 PCM 或叠加强制省电补丁。

主机模拟测试只能证明路由和释放规则，不代替上述真机验收。分析页面暂停也不能单凭现象判断内存不足，更不能据此自动开启曾触发内核异常的 zram。
