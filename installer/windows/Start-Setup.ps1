param([switch]$VerifyOnly, [switch]$SelfTest)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
Set-Location -LiteralPath $root
$result = 1
$transcript = $false
try {
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') {
        throw 'This package requires Windows 10/11 x64 (Intel/AMD).'
    }
    $manifestPath = Join-Path $root 'runtime-manifest.json'
    if (-not (Test-Path -LiteralPath $manifestPath)) {
        throw 'Download and fully extract the Windows bundled ZIP from Releases. The source ZIP has no runtime.'
    }
    Write-Host 'Checking bundled installer, Python and ADB...'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($manifest.schema -ne 1 -or @($manifest.files.PSObject.Properties).Count -eq 0) { throw 'Invalid runtime manifest.' }
    foreach ($file in $manifest.files.PSObject.Properties) {
        $relative = $file.Name
        if ($relative -match '(^/|\\|:|(^|/)\.\.?(/|$))') { throw 'Unsafe manifest path.' }
        $path = Join-Path $root $relative
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing package file: $relative. Extract the entire ZIP again." }
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $file.Value) {
            throw "Package checksum mismatch: $relative. Download and extract a clean copy."
        }
    }
    foreach ($required in @('runtime/python/python.exe', 'runtime/adb/adb.exe', 'runtime/adb/AdbWinApi.dll', 'runtime/adb/AdbWinUsbApi.dll', 'installer/bundled_entry.py')) {
        if (-not $manifest.files.PSObject.Properties[$required]) { throw "Missing runtime manifest entry: $required" }
    }
    if ($VerifyOnly) { Write-Host 'Package integrity verified. No USB/device commands executed.'; exit 0 }
    $python = Join-Path $root 'runtime\python\python.exe'
    $entry = Join-Path $root 'installer\bundled_entry.py'
    if ($SelfTest) {
        & $python -I $entry --self-test
        exit $LASTEXITCODE
    }
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Write-Host 'Requesting administrator permission for USB volume access...'
        $powershell = Join-Path $PSHOME 'powershell.exe'
        $arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '"'
        $child = Start-Process -FilePath $powershell -ArgumentList $arguments -Verb RunAs -WorkingDirectory $root -Wait -PassThru
        exit $child.ExitCode
    }
    $logDir = Join-Path $root 'zx300-setup\logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $log = Join-Path $logDir ('setup-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID + '.txt')
    Start-Transcript -LiteralPath $log | Out-Null
    $transcript = $true
    Write-Host "Log: $log"
    & $python -I $entry --apply --interactive
    $result = $LASTEXITCODE
    if ($result -ne 0) { Write-Host 'Setup stopped. Keep zx300-setup, backups and logs; do not delete the transaction to retry flashing.' }
    else { Write-Host 'Setup finished. Review the result above.' }
} catch {
    Write-Host ('Setup stopped: ' + $_.Exception.Message) -ForegroundColor Red
    $result = 1
} finally {
    if ($transcript) {
        Stop-Transcript | Out-Null
        Read-Host 'Press Enter to close this administrator window' | Out-Null
    }
}
exit $result
