# 网易云声音实验室

## 播放与解码

网易云用 `cloud-player` 管理有线输出。默认 Rust 构建校验 Sony 2.02 的 MP3 和 FLAC 解码库，读取完整缓存后通过 PCM4 输出。在线有线歌曲需要先下载完成。播放队列、暂停、进度和音量都由网易云控制。蓝牙播放沿用各自的解码和输出路径。

播放页保留音质标签。旁边的采样率来自当前解码进程返回的音频帧。声音实验室只处理 Remix 取得的 PCM，无法由此判断原厂 DSEE 是否生效。详见 [PCM 播放路径](PCM_OUTPUT_PATH.md)。

## Remix 音效实验

下表描述 Remix 解码进程内的音效。仅在播放服务明确支持 Remix 实验音效时才显示开关。三个开关初始均关闭。修改后自动保存到本机 `/data/rockbox-zx300/native-cloud-dsp`，下一次启动解码器时使用。退出网易云或重启后仍保留偏好。保存失败时保留旧值，界面提示重试。

播放键与底部快捷按钮之间显示音效标签。彩色表示解码器正在使用该项，灰色表示已选择但当前未处理。「待生效」表示下次起播时应用，「不适用」表示当前歌曲或输出不支持。切换开关不会中断当前播放，关闭后当前正在处理的效果会保留到本曲解码结束。HX 标签只显示推荐结果。

| 开关 | 作用 | 限制 |
| --- | --- | --- |
| HX 自动推荐 | 根据音色、周期、能量变化，在标准、女声、男声、打击乐、弦乐五种预设之间给出建议 | 推荐本身不修改 PCM。不会切换原厂预设 |
| 高频重建 | 从已有频带推断部分谐波和瞬态能量，叠加受限的高频信号 | 限 128 kbps MP3。遇到其他或未知帧码率，本次解码余下部分关闭补偿。可能增加杂音 |
| Z1 慢滚降 | 以线性相位 FIR 近似 DMP-Z1 慢滚降滤波器的带内响应 | 4 帧延迟。只模拟一项滤波特性，不涵盖功放、DAC 或整机音色 |

适用于 Remix 输出的有线 3.5 mm 和 4.4 mm、44.1 或 48 kHz 双声道 MP3 和 FLAC。高频重建不处理 FLAC。蓝牙、其他采样率、单声道和多声道均跳过这三项。跳过时保留原有输出处理。分析在补偿和滤波之前进行，频谱页读取处理以后的数据。对照音色时建议一次只开一项。

## 模型、参考与复现

- [HX 选型器与训练方式](../tools/native-cloud/rust-lite/hx_select_notes.md)使用 11 棵决策树和稳定窗口。独立合成留出集匹配 896/1000。音色偏移集的弦乐仅匹配 89/200。预设名不表示识别了演唱者身份。
- [高频模型](../tools/native-cloud/rust-lite/treble.rs)使用 96 字节权重。可在 rust-lite 目录用 `rustc --edition=2021 -O --cfg treble_fit treble_train.rs -o fit` 后运行 `./fit candidate.rs`，与 `treble_weights.rs` 比较。模型无法确定丢失的相位。11 组合成立体声经两种采样率、三种码率的 LAME 编码和 minimp3 解码后，强制开启补偿使 128 kbps 高频包络平均绝对误差降低约 0.514 dB，时域波形误差略升。192 和 320 kbps 没有稳定收益，因此实际播放器跳过。
- [Stereophile 对 DMP-Z1 的测量图 9](https://www.stereophile.com/content/sony-dmp-z1-digital-music-player-measurements)给出 Slow 在 44.1 kHz 下约 18 kHz 衰减 3 dB。[九抽头滤波器](../tools/native-cloud/rust-lite/remix_dsp.rs)用此点约束曲线。48 kHz 按采样率比例推算，未用硬件验证。

## 构建与验证

在仓库根目录执行以下 Rust 测试。每个解码进程为实验音效状态预留 2048 字节，解码器和缓冲另计。切歌或跳转会重置滤波器与推荐历史。

```sh
src=tools/native-cloud/rust-lite
rustc --edition=2021 --test -O "$src/remix_dsp.rs" -o dsp-test
./dsp-test --nocapture
rustc --edition=2021 --test "$src/policy.rs" -o policy-test
./policy-test
```

完整构建由 `tools/build_native_cloud.sh` 或 `scripts/build_first_install_native.sh` 依次调用启动器与播放器构建脚本。两个程序和 QML 应来自同一份源码。禁用 Rust 构建时页面显示服务不支持。桌面测试和 ARM 交叉链接尚未覆盖实机负载、长时息屏、两种插孔切换与真实音乐听感。
