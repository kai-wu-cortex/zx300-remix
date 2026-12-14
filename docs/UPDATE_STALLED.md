# WALKMAN 更新条停滞时如何检查

如果电脑报 `0x80045214`，播放器仍停在 WALKMAN 更新条，**保持供电和 USB 连接，防止电脑睡眠。不要切换共享、强制重启、反复打开安装器或执行另一个更新。** 可以只退出已明确报错的 Sony 窗口，保留 Remix 助手等待回执。不要删除任何安装目录和备份。

电脑等待超时不能证明设备停止了写入。请拍下进度条并记录最后变动时间。若进度条长时间固定，请联系[索尼支持](https://www.sony.com.cn/zh-cn/cms/contactus.html)，说明使用了社区修改包、机型、屏幕状态和停滞时间。[索尼 2.02 更新说明](https://service.sony.com.cn/download/firm/00002817.html) 要求更新过程中保持连接。

## 只检查原电脑

请使用当时确认 UAC 的 Windows 账户，以管理员身份打开 PowerShell 5.1 或更高版本，再运行以下代码。安装器的事务目录只允许管理员和 SYSTEM 读取，因此普通窗口可能读不到。若当时输入了另一位管理员的凭据，需要使用那个账户。无需修改目录权限。

代码只读电脑上的安装记录，不枚举 USB、不访问播放器、不联网。最多显示三条记录，按最近修改时间排序。

```powershell
& {
  $ErrorActionPreference = 'Stop'
  try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { 'Administrator PowerShell required'; return }
    $base = Join-Path $env:LOCALAPPDATA 'ZX300-Remix\portable'
    if ($base -notmatch '^[A-Za-z]:\\' -or [IO.DriveInfo]::new($base.Substring(0,3)).DriveType -ne 'Fixed') { 'No local folder'; return }
    function Test-RemixPlainItem($item) {
      return (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0)
    }
    foreach ($p in @($env:LOCALAPPDATA, (Split-Path -Parent $base), $base)) {
      if (!(Test-RemixPlainItem (Get-Item -Force -LiteralPath $p))) { 'Folder unavailable'; return }
    }
    $journals = foreach ($dev in (Get-ChildItem -Force -LiteralPath $base -Directory)) {
      if ($dev.Name -cnotmatch '^[0-9a-f]{64}$' -or !(Test-RemixPlainItem $dev)) { continue }
      foreach ($tx in (Get-ChildItem -Force -LiteralPath $dev.FullName -Directory)) {
        if ($tx.Name -cnotmatch '^[0-9a-f]{16}$' -or !(Test-RemixPlainItem $tx)) { continue }
        try { $file = Get-Item -LiteralPath (Join-Path $tx.FullName 'journal.json') -Force }
        catch [System.Management.Automation.ItemNotFoundException] { continue }
        if ($file -and !$file.PSIsContainer -and (Test-RemixPlainItem $file) -and $file.Length -le 16384) { $file }
      }
    }
    if (!$journals) { 'No journal found'; return }
    foreach ($file in ($journals | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 3)) {
      $j = Get-Content -Raw -Encoding UTF8 -LiteralPath $file.FullName | ConvertFrom-Json
      if ($j.source -isnot [string] -or $j.source -cnotin 'factory','installed','restored-stock' -or
          $j.target -isnot [string] -or $j.target -cnotmatch '^\d{1,3}\.\d{1,3}\.\d{1,3}\z' -or
          $j.phase -isnot [string] -or $j.phase -cnotin 'preparing','prepared','staging','staged','sony-intent','awaiting-device','application-resuming','application-staging','application-committed','handoff-started','activation-intent','acknowledged','verified' -or
          $j.policy -isnot [string] -or $j.policy -cnotin 'full','explicit-skip') { 'Unknown journal format'; continue }
      '{0:MM-dd HH:mm:ss}  {1}  {2}  {3}  {4}' -f $file.LastWriteTime,$j.source,$j.target,$j.phase,$j.policy
    }
  } catch [System.UnauthorizedAccessException] {
    'Access denied; use the account that approved installation UAC'
  } catch { 'Local journal unavailable; keep existing records' }
}
```

每行依次显示本地记录修改时间、安装来源、目标版本、阶段和备份选择。根据时间核对本次安装。只分享对应的一行和遮住身份信息的屏幕照片，勿发送原始日志、账号、序列号或备份。

- `factory` 表示原厂首装，`installed` 表示升级或同版重装，`restored-stock` 表示恢复原厂后重装。
- `sony-intent` 表示助手已记录启动 Sony 窗口的意图。`awaiting-device` 表示该窗口已退出，电脑尚未记录下一阶段。两者都无法判断设备当前是否在写入。
- `application-*`、`handoff-started` 和 `activation-intent` 对应应用部署与激活。`acknowledged` 表示已确认回执，仍需核验应用文件。
- `verified` 表示那条电脑记录完成了验收。若播放器仍在更新，可能看到的是旧记录，仍应保持连接。
- 没有记录或显示无法读取时，保留现场。不能据此认定从未写入。

## 图中的 commit-66

`ValueError / commit-66` 对应 1.1.0 和 1.1.1 的首装引导等待超时。计时从 Sony 窗口退出后开始，分别为 12 分钟和 20 分钟。这一轮助手尚未调用应用部署，设备端引导可能已经执行了一部分。

“等待 ADB 回连”也可能出现在曾短暂识别到目标播放器、随后再次断开的情况下。该文字无法证明驱动缺失。播放器仍停在 WALKMAN 更新条时，先保持连接并核对原事务，不能靠安装驱动、延长电脑等待或再开 EXE 判断恢复成功。

## 首装目录检查缺陷

已从 1.1.1 的实际打包脚本中复现一处失败。原厂恢复环境没有预先建立或挂载 `/opt2`，首装程序却提前检查这个路径的剩余空间。路径不存在时检查退出。索尼恢复脚本接到首次脚本非零退出码后，记录失败并退出，这个分支没有执行重启，可能保留更新画面。

此前隔离夹具预建了 `/opt2`，因此没有覆盖这个条件。该缺陷能解释更新条固定后电脑等待回连超时，但尚未获得反馈设备的恢复日志，不能断言它就是那台机器的实际失败点。

源码已将原厂首装临时目录改到恢复环境已有的 `/dev/shm` 独立子目录，检查可写、可执行的 tmpfs 挂载、至少 64 MiB 可用空间以及目录未被占用。机型、分区、接口哈希和事务准入保持。该修改会改变首装 UPG，必须随新版本独立验证和发布。**v1.1 发布页现有的 1.1.1 EXE 尚不包含此修正，请暂停原厂首装。**

已经启动的事务仍须保留原 EXE 和原件。即使播放器恢复主界面，也应先用原包核验两阶段引导、备份与事务，再决定接续方式。不能用新生成的包替换旧事务，也不能删除记录重新首装。
