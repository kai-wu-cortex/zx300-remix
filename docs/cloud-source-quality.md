# 网易云音源与音质

设置 → 音源与音质保留原默认 128 kbps 路线，并支持 `standard`、`exhigh`、`lossless`、`hires`、`jyeffect`、`sky`、`jymaster`、`vivid` 八个请求级别。选择会保存到本机，下次获取歌曲时生效；不会打断当前歌曲。在线缓存按所选级别匹配，同一歌曲的新音质下载完成后替换旧缓存。离线和原厂蓝牙缓存播放仍可使用已有版本，页面显示实际音源信息。

这些选项是请求级别。账号权限、歌曲版本和服务端决定实际返回结果；界面区分所选级别、实际返回级别、文件格式和输出链路。不会把降级返回的 MP3/FLAC 标为 Hi-Res，也不会绕过完整播放权限。高阶级别返回不可用时，请选其他音质。Hi-Res 的 24 bit/96 kHz 是常见规格，不保证每首歌都提供。

MP3 保持渐进播放。FLAC 完整下载并核对 MD5 后开始播放，单文件上限 512 MiB，下载总时限 30 分钟，最多 32 次有界恢复尝试，并先检查可用存储。大文件在蓝牙热点下等待较长。历史缓存文件名仍使用 `.mp3`，播放器按内容识别 MP3/FLAC；文件后缀不代表实际格式。

FLAC 以 32 位 PCM 解码，支持单声道至 8 声道、8–192 kHz。有线输出使用原采样率及 S32 PCM 容器保留 24 位精度，前提是硬件接受该格式。多声道混合为双声道；蓝牙输出转换为 48 kHz/16 bit，再经过现有蓝牙链路。环绕声级别作为音源请求支持，不承诺全景声渲染或蓝牙无损输出。

请求协议改写自 [Suxiaoqinx/Netease_url](https://github.com/Suxiaoqinx/Netease_url/blob/9a2df50ca2a6fade8e248ed0a62efbc1dd0f5fe5/music_api.py)，MIT 许可保留于 `tools/pan/NETEASE_URL_LICENSE`。在现有设备端 curl/mbedTLS 内实现 EAPI AES/MD5 封装，`sky` 使用 `immerseType=c51`，直接连接网易云，不部署第三方账号代理。账号与设备资料不上传其他服务。

FLAC 解码使用 [dr_flac](https://github.com/mackron/dr_libs/blob/dfbebc36e7a17a0f9511798c1bd77d96f0e74413/dr_flac.h)，原样保留 MIT-0 许可，SHA-256 `bd569c910a7c465e481fd50af84e2871e81e2154e30ac510d98f953cc0d5a546`。

验证包含全部级别的加密请求、偏好持久化/非法输入、缓存匹配和替换、FLAC 校验前不启动、下载恢复及 Qt 交互。实机另以合成 24 bit/96 kHz 样本验证精确解码、定位、无效文件拒绝、有线 S32 输出和蓝牙 48 kHz/16 bit 输出；静音测试不能代替人工听音验收。更新需保留安装事务与机型/接口校验，并备份实际替换文件。
