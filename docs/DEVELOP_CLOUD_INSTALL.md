# develop 云音乐首装与验收

仅用于明确指定 develop 且已装匹配的 Wampy 1.14.1、尚无 Remix 的设备。常规源码入口仍核验 main。此流程保留 Sony 的启动配置和磁盘上的平台插件，使用原 Wampy 启动入口托管云音乐。不要把本流程用于覆盖安装、恢复中断的固件更新或执行旧版 EXE。

## 准备

在与上游同一提交的干净 develop 工作树中，准备本地编译的 ARM 目录 NATIVE（含 build.json）、蓝牙客户端目录 PAN（含 pan-build.json），以及 DEPS（固定的 CA 和授权文件）。清单及摘要见 installer/first_install/develop.py。仅把自行核验的构建输出作为输入，构建记录是本地文件，不能证明第三方二进制的来源。

以下命令中的大写路径需要替换为本机路径。单独连接一台空闲播放器，关闭存储共享。BACKUP 必须是新建前的本机路径。此开发入口只支持用户事先明确选择跳过整区备份的情形。若需整区备份，先停止并单独完成备份。Wampy 与 Sony 启动配置仍会在电脑和播放器分别保存并校验。

~~~sh
python scripts/check_install_source.py --develop
python scripts/package_develop_cloud.py --native NATIVE --pan PAN --deps DEPS --bundle BUNDLE.zip
python installer/first_install.py doctor
python installer/first_install.py install BUNDLE.zip --backup-dir BACKUP --develop-build NATIVE PAN DEPS --skip-system-backup
~~~

## 安装与首次启动

确认预检通过、机型和提交正确后，仅在上面最后一行追加 --apply 执行一次。收到成功回执并核实系统恢复只读、设备未自行重启后，正常重启一次。保留 ZIP、两端备份、事务及旧更新文件。USB 中断时先核对原事务，勿反复安装或清理暂存。

等待 Sony 主页稳定、关闭存储共享，先不播放，执行验收。

~~~sh
python installer/first_install.py verify --bundle BUNDLE.zip --backup-dir BACKUP
~~~

确认当前 Sony 界面与原 Wampy 均正常后，在验收命令后追加 --accept。未确认前仅允许一次试启动，试启动后再次开机会直接运行原 Wampy。保留 BACKUP 中的 receipt.json 和 verified.json。设备上如需暂停加载，可在内置存储根目录创建空文件 ZX300_REMIX_DISABLE 后正常重启。

## 回退

退出云音乐并断开热点，保留配对。运行下列只读检查，确认需要回退后追加 --apply。回退会核对原事务、原件和当前文件，恢复 Wampy，保留用户数据和备份。回退成功后正常重启。

~~~sh
python installer/first_install.py rollback --backup-dir BACKUP
~~~
