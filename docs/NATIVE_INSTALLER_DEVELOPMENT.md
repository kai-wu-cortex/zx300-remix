# Windows 原生固件安装器开发状态

日期：2026-12-12。分支：`cortex/native-firmware-installer`。

**目标仍未完成，当前文件不能当作新的正式 Remix 安装包。** 用户选择保留音乐、先继续开发；本轮没有写入播放器、刷写或重启。

## 已实现并验证的部分

- 中文 Win32 窗口，含设备检测、明确的系统备份跳过选项、进度、结果说明和本地记录入口。已在当前 Windows 上打开检查，界面验证版不能安装。
- 去掉 Python/.NET/UCRT 启动依赖。编译目标为 Windows 7，EXE 导入限制为 KERNEL32、USER32、GDI32、COMCTL32、SHELL32、ADVAPI32。完整传输分支也编译并运行纯自测。静态依赖检查不能替代 Win7 实测。
- 固件载荷按至多 8 MiB 的条目重建到内部存储，校验每块与完整归档。不会在 recovery 的 `/tmp` 中展开整包。
- 已有 Remix 的文件事务、原件备份、强制 boot 备份、默认完整系统备份和明确跳过记录；重新进入 recovery 时只恢复原件，不继续向前安装。
- 中断复制留下的半截临时文件、提交后写了一半的元数据、回执暂存文件均保留作为证据。未知事务不清除。
- 打包时重建预期脚本，与 UPG 中的实际条目逐项比较；校验清单必须完整覆盖载荷，核验器代码也必须匹配。
- 正常启动后检查 boot、所有安装文件、原件备份、Sony 状态和只读挂载，再产生与请求绑定的回执；电脑读到回执后确认交接。

## 验证边界

最终电脑侧汇总：**37 项测试通过，0 失败、0 错误**；运行期间源码摘要未变化。包含 6 种电脑确认记录中断情形，以及回执暂存、提交后元数据中断和校验清单缺失等子场景。记录保存在本机 `outputs/native-firmware-installer/host-verification-r2/`，没有设备访问。

电脑夹具使用普通文件模拟分区；挂载、NVP、提取器和部分系统接口被模拟。它能验证脚本执行顺序、拒绝条件、失败回退及证据保留，**不能证明真实 recovery 启动、物理断电恢复或真机安装已成功**。

界面验证版不含固件，`--self-test` 只运行纯计算检查。没有把测试通过的部件误标为已通过整轮安装。

## 尚需完成

1. 干净原厂首装与受校验的两阶段启动引导接线，以及所有引导修改的原件备份和回退。
2. 已发布旧 UPG/请求的明确关联与保留，以及下一次原生版本升级对上一事务的核对。
3. 完整 recovery 用户空间、原厂首装、已有 Remix 升级与失败恢复的真机验证。
4. Windows 7 SP1 x64 的启动、中文路径、USB 通信及整轮验证。

当前播放器约有 861 MiB 可用，低于完整安装测试的空间门槛；未移动音乐，也未删除备份和事务。Mac 按用户要求后续再做。

## 本机开发验证

设置 `ZX300_TEST_CC` 为已有 Zig 编译器路径，显式运行这些模块：

```
test_firmware_payload
test_sony_upg
test_standalone_transaction
test_native_installer_state
test_native_windows
test_native_overlay
test_native_receipt
test_native_recovery
test_native_recovery_flow
```

`tools/package_native_windows.py` 不传 `--package` 时只生成不可刷写的界面验证版。传入固件目录时必须通过清单、脚本、条目、载荷、USB 工具和 EXE 导入检查；这仍不构成发布验收。
