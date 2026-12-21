# 声音实验室与 Sony 原厂播放

## 当前 develop 的网易云有线播放

默认 Rust 构建在网易云内处理 3.5 mm 和 4.4 mm 点歌。在线歌曲从已就绪的分片起播，已有缓存直接读取。进度、暂停、音量和切歌仍由网易云控制。「… → 查看解码状态」在收到首帧通知后显示固件 MP3 或 FLAC 解码。两种蓝牙输出保留原有方式。此改动不涉及 AstraPod 或其他独立应用。

[固件解码库接入](SONY_FIRMWARE_PLAYBACK.md)已通过 ZX300A 静音分片解码测试，仍需实测网易云联网连续播放。声音实验室处理的是 Remix 拿到的 PCM。没有把在线播放交给 Sony PlayerService 或 SoundServiceFw，也没有验证原厂 DSEE HX 或 DSEE AI 对该信号生效。

## Remix 音效实验

播放页音质旁边的数字是固件解码库返回音频帧时的实际采样率。已入库的完整歌曲另有[交给 Sony 播放的实验入口](SONY_FIRMWARE_PLAYBACK.md#从网易云交给-sony-播放完整缓存)。交接后 Remix 退出解码，下面的实验音效也随之停止。

下表描述 Remix 解码进程内的音效。仅在播放服务明确支持 Remix 实验音效时才显示开关。三个开关初始均关闭。修改后自动保存到本机 `/data/rockbox-zx300/native-cloud-dsp`，下一次启动解码器时使用。退出网易云或重启后仍保留偏好。保存失败时保留旧值，界面提示重试。

播放键与底部快捷按钮之间显示音效标签。彩色表示解码器正在使用该项，灰色表示已选择但当前未处理。「待生效」表示下次起播时应用，「不适用」表示当前歌曲或输出不支持。切换开关不会中断当前播放，关闭后当前正在处理的效果会保留到本曲解码结束。HX 标签只显示推荐结果。

| 开关 | 作用 | 限制 |
| --- | --- | --- |
| HX 自动推荐 | 根据音色、周期、能量变化，在标准、女声、男声、打击乐、弦乐五种预设之间给出建议 | 推荐本身不修改 PCM。可在交接确认框为本曲选择按建议切换原厂预设 |
| 高频重建 | 从已有频带推断部分谐波和瞬态能量，叠加受限的高频信号 | 限 128 kbps MP3。遇到其他或未知帧码率，本次解码余下部分关闭补偿。可能增加杂音 |
| Z1 慢滚降 | 以线性相位 FIR 近似 DMP-Z1 慢滚降滤波器的带内响应 | 4 帧延迟。只模拟一项滤波特性，不涵盖功放、DAC 或整机音色 |

适用于 Remix 输出的有线 3.5 mm 和 4.4 mm、44.1 或 48 kHz 双声道 MP3 和 FLAC。高频重建不处理 FLAC。蓝牙、其他采样率、单声道和多声道均跳过这三项。跳过时保留原有输出处理。分析在补偿和滤波之前进行，频谱页读取处理以后的数据。对照音色时建议一次只开一项。

## 旧版整曲交接对照

仅供启动器编译时显式指定 `ZX_SONY_LIBRARY_ONLY` 的对照构建使用。默认构建无需以下步骤。

1. 选择有线输出后点歌。已有完整缓存会直接核对，网络歌曲需要先下载整首并写入 MUSIC/NetEase。下载期间不会开始有线播放。
2. 文件核对完成后，播放页提示文件名。点「退出并返回 Sony」并等待应用确认释放。取消后可用播放键重新请求交接，或在「…」中选择「用 Sony 播放缓存歌曲」。
3. 从 Sony「文件夹 → 内部存储器 → MUSIC → NetEase」手动选择同一文件。进入 Sony「更改播放画面 → 分析」的信号视图。原厂播放由 Sony 管理，不叠加上述两个 Remix 音效。
4. 交接后 3 分钟内，只有同一缓存文件的读取位置与原厂输出指针同时推进，才显示「已核对缓存读取」。若原厂预读完整首、同时打开其他歌曲、文件变更或信息过期，界面可能没有匹配提示。仅看到 SoundService 表明输出服务已核实。
5. 到 Sony 声音设置查看或手动选择设备支持的 DSEE 预设。分析页的「上次设置」来自原厂界面最近一次稳定读数。开关、输出格式和文件读取都不能判定具体 AI 算法已经执行。

旧版对照构建仅引导用户手动操作。默认开发构建的整曲交接和单次 HX 选型另见上文。原厂路径的条件和既有实测见[原厂音频链调查](SONY_FIRMWARE_PLAYBACK.md)。

## 模型、参考与复现

- Sony 2.02 镜像里的三份 DseeAi 模型内容相同，各自的配置不同。已检查的机内 SoundServiceFw 与社区适配器要求的版本不一致。未载入、复制或分发 Sony 模型、库或第三方适配器。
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

完整构建由 `tools/build_native_cloud.sh` 或 `scripts/build_first_install_native.sh` 依次调用启动器与播放器构建脚本。两个程序和 QML 应来自同一份源码。禁用 Rust 构建时页面显示服务不支持。桌面测试和 ARM 交叉链接尚未覆盖实机负载、长时息屏、两种插孔切换、原厂交接与真实音乐听感。
