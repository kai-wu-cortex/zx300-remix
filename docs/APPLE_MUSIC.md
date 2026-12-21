# Apple Music 曲库

## 2026-12-16 独立播放适配记录

目标是 ZX300 自己联网、授权和播放，拔掉 USB 后可用。电脑可以用于一次性开发者签名和配置。电脑、手机代播及 USB-DAC 均不计入验收。现有二维码仅是歌曲链接。

| 项目 | 已核对的结果 |
| --- | --- |
| 源码范围 | 当前候选包含独立入口、曲库、搜索、详情、二维码、本地签名工具和运行环境诊断。它们是曲库原型，不构成 ZX300 本机 MusicKit 授权播放环境。安装来源以实际发布并重新获取的完整提交号为准。 |
| 接口 | 电脑上已通过官方曲库和搜索验证。隔离浏览器中 MusicKit JS 加载中国区榜单和中文搜索各 20 项，未登录的测试曲目返回 30 秒试听，静音播放到 2 秒后暂停。该测试未使用订阅账号，无法证明机内播放或整首播放。电脑播放及 USB 交接实验已移出源码。 |
| 目标设备 | 只读核验到 ARMv7 Linux 3.10.26、glibc 2.23、467508 KiB 内存，交换区为 0，存在 EGL、GLES2 和帧缓冲。Sony 2.02 镜像使用 Qt 5.3.2。未发现可用的网页引擎、Android 应用框架或已集成的 GStreamer。 |
| 当前缺口 | [MusicKit](https://developer.apple.com/musickit/) 提供 Apple 平台、Android 与网页接入方式。设备的 Qt Quick 脚本环境不能直接承载 MusicKit JS。开发者令牌只解决曲库访问，授权播放需要可用的官方播放环境。 |

如继续探索 [嵌入式 WPE WebKit](https://wpewebkit.org/about/a-good-choice.html)，先在隔离环境核对 ARMv7、glibc、GStreamer、图形和受保护媒体支持，再验证 Apple 的用户授权及订阅。仅加载网页或看到曲库不算通过。最后必须在 ZX300 上独立播放超过试听长度，验证进度、暂停、切歌、拔线息屏、唤醒、实际输出和退出时的资源回收。保留原厂系统，不借用其他平台的授权组件，不启用 zram。

## 设备曲库

在 Sony 主界面第二页点 **Apple Music**。入口使用第二页空位，避开原生图标。第二页已满时入口隐藏。首次打开前先连好蓝牙热点，核对日期，并按下文单独配置本机开发者令牌。

- 默认显示中国大陆热门歌曲。右上角可切换中国香港、中国台湾、美国、日本和英国。
- 点搜索框，用拼音、英文或数字输入歌曲名或歌手。榜单和搜索各显示前 20 首。
- 点歌曲查看封面、专辑、歌手和曲长。用手机扫描二维码，在 Apple Music 中打开对应歌曲。二维码只包含 Apple 歌曲链接。
- 点左上角逐级返回，退出后释放界面和曲库请求。不会修改网易云的登录、缓存、音量或队列。

本版接入 [Apple Music API 曲库](https://developer.apple.com/documentation/applemusicapi)。开发者令牌只用于访问曲库。ZX300 上尚未接入 [MusicKit 授权播放环境](https://developer.apple.com/musickit/)，不在播放器上播放试听片段或完整歌曲，也不登录 Apple 个人音乐资料库。手机播放遵循手机上的 Apple Music 账号、订阅和地区权限。

## 在电脑上配置

使用自己的 Apple Developer 媒体服务密钥和 Team ID，参阅 [Apple 开发者令牌文档](https://developer.apple.com/documentation/applemusicapi/generating-developer-tokens)。签名工具使用装有 `cryptography` 的 Python 3。在仓库根目录运行下列 PowerShell 示例。用自己的本机路径替换示例，Team ID 文本文件仅包含 10 位团队标识。Key ID 默认取自文件名末尾，文件名不含标识时用 `--key-id` 指定。

```powershell
$key = 'C:\Private\AuthKey_XXXXXXXXXX.p8'
$team = 'C:\Private\team-id.txt'
python -B tools/apple_music_token.py --key $key --check-key
python -B tools/apple_music_token.py --key $key --team-file $team --store cn
```

第一条命令仅检查本地密钥。第二条在内存中签发 10 分钟令牌，直连 Apple 验证榜单和搜索。两条命令均不写播放器。不要把 .p8、令牌或个人资料放进仓库、安装包、截图或工单。

### 已验收的源码升级设备

下列操作仅适用于已有本机 `installer/source_upgrade.py` 验收档案、且已安装此 App 的播放器。接入唯一一台设备并关闭 USB 存储共享。确认需要为该设备配置或续期后执行。

```powershell
$work = 'C:\Local\device-source-本次提交短哈希'
$adb = 'C:\Local\platform-tools\adb.exe'
python -B tools/apple_music_token.py --key $key --team-file $team --install $work --adb $adb --days 30
```

工具会先检查 Apple 接口、本次安装回执和已装程序摘要。它只把签好的开发者令牌传到设备的 `/data/rockbox-zx300/apple-music/developer-token`。本地中转文件在操作后清理，设备目录权限为 0700，文件权限为 0600。令牌默认 30 天到期，可选 1 到 180 天。续期时重复上面的操作，成功后重新打开 App，无需重启。无相符档案时不要复制其他设备的回执或凭证。

## 构建和验证

App 与 Sony 入口由 `tools/build_sony_cloud_script.py` 打包。启动器通过本机接口调度独立子命令。曲库请求固定发往 Apple，缩略图走单独的 HTTPS 请求，不附带开发者令牌或网易云账号。播放器只保留一页结果，封面按可视区域请求，限制为 160 × 160 JPEG，压缩图最多保留 6 张，每张不超过 96 KiB。

本机可运行 `python -B -m unittest discover -s tests -p test_apple_music_token.py` 和 `python -B tools/test_sony_cloud_init.py --require-node`，并用 Qt Quick Test 运行 `tools/native-cloud/tests/tst_apple_music.qml`。C 测试位于 `tools/apple-music/test_catalog.c` 和 `test_service.c`，分别链接 cJSON、cJSON 加 qrcodegen。离线测试不需要真实密钥。

真机验收时检查第二页入口、蓝牙热点、中文搜索、封面滚动、二维码与歌曲对应、退出后原生滑动和网易云播放。电脑端离屏测试不覆盖 ZX300 的旧版 Qt、网络和内存表现。
