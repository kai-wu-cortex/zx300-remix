# 音乐+ Apple Music 适配记录

这份记录针对「音乐+」内的历史来源原型。Sony 桌面的独立应用请参阅 [Apple Music 曲库与配置](APPLE_MUSIC.md)。两者使用不同的入口和配置路径。

2026-12-10：用户确认没有 MusicKit 开发者配置。本实现是独立音乐+的曲库 worker 原型，尚未接入 App 调度器或安装到播放器，不是 Apple Music 完整播放支持。

## 已实现

- 自行编写 `tools/music-plus/apple_catalog.c`，请求官方 `api.music.apple.com/v1/catalog/{storefront}/search`，只搜索歌曲，最多返回 20 条。未复制 musicdl 客户端代码。
- HTTPS 验证、固定官方主机、禁止重定向、不使用代理；5 秒连接超时、15 秒总超时、响应最多 512 KiB，支持进程取消。设备版绑定现有蓝牙网络接口 bnep0。
- 令牌仅从设备本地 `/data/rockbox-zx300/music-plus/apple-developer-token` 读取；拒绝符号链接、非本用户拥有或允许组/其他用户访问的文件。程序不接收私钥、不输出令牌。缺失或文件不合规返回 `developer_token_required`，不会发送请求。签名和到期由 Apple 校验；未实现令牌生成或续期。
- 结果身份包含 `apple:地区:歌曲ID`。保留歌曲时长，试听仅有 `previewAvailable` 标记；没有把试听 URL 暴露为完整音频。`fullPlayback`、`previewPlayback`、每首歌的 `playable` 均为 false。
- 音乐+来源页显示“待配置 · 完整播放未接入”，不允许勾选。界面与原生服务的播放、加入队列入口拒绝 Apple 及其他未适配来源，防止数字 ID 被交给网易云后端。原网易云 App 文件未因本次适配改变。

## 验证

- 本机 C 解析测试通过：地区和平台身份、重复 ID 去重、非法 ID、空结果、损坏响应、试听与完整歌曲分离。
- 本机资料库测试通过，新增 Apple 曲目不能走网易云播放通道的断言。
- Qt 音乐+测试 10 项通过（包含初始化和清理）：新增未配置状态、Apple 播放和加入队列拒绝、网易云播放动作正常传递。
- Apple worker ARM 交叉编译通过；新服务与旧 launcher 的编译兼容性检查通过。后者仍是 `DO-NOT-INSTALL-compile-check`，不得部署。
- 未进行带令牌的官方实时搜索、设备 worker 运行、试听或完整歌曲播放测试；没有安装、重启或写入设备事务。缺令牌返回路径目前只做源码检查，未作设备运行验证。

## 尚缺

开发者令牌解决曲库 API 准入，不能单独提供完整歌曲播放。官方 MusicKit 提供 Apple 平台、Android 和 Web 播放集成；当前 ZX300 的 Linux/Qt 原型没有接通这些授权播放环境。音乐+本身还缺独立 launcher、服务 endpoint 和跨 App 音频所有权协调，见 [整体记录](MUSIC_PLUS.md)。获得令牌后仍须先完成独立服务接线及实时接口测试，再单独验证用户授权、订阅、媒体解码和播放生命周期。

## 依据

- [Apple 开发者令牌要求](https://developer.apple.com/documentation/applemusicapi/generating-developer-tokens)
- [MusicKit 平台与授权播放能力](https://developer.apple.com/musickit/)
- [musicdl Apple 客户端研究参考](https://github.com/CharlesPikachu/musicdl/blob/master/musicdl/modules/sources/apple.py)

没有采用外部 wrapper、第三方令牌或解密服务。没有上传用户账号、设备数据或备份。
