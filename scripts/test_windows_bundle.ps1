# Integration test the actual release ZIP without installed Python/ADB in PATH.
param([Parameter(Mandatory=$true)][string]$Archive)
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:RUNNER_TEMP 'ZX300 bundle test'
$archivePath = (Resolve-Path -LiteralPath $Archive).Path
# Unicode and shell-special characters must survive cmd -> PS -> Python.
$root = Join-Path $root ([string][char]0x4E2D + [char]0x6587 + ' & space')
New-Item -ItemType Directory -Path $root -Force | Out-Null
Expand-Archive -LiteralPath $archivePath -DestinationPath $root -Force
$oldPath = $env:PATH
$oldHome = $env:PYTHONHOME
$oldPythonPath = $env:PYTHONPATH
$shell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
try {
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    $env:PYTHONHOME = 'Z:\deliberately-invalid-python-home'
    $env:PYTHONPATH = 'Z:\deliberately-invalid-python-path'
    Push-Location -LiteralPath $root
    try {
        & $shell -NoProfile -ExecutionPolicy Bypass -File .\installer\windows\Start-Setup.ps1 -VerifyOnly
        if ($LASTEXITCODE -ne 0) { throw 'Package verification failed' }
        & "$env:SystemRoot\System32\cmd.exe" /d /c 'Install-Walkman-One.cmd -SelfTest < NUL'
        if ($LASTEXITCODE -ne 0) { throw 'Double-click entry/runtime self-test failed with isolated PATH' }
        & .\runtime\python\python.exe -I .\installer\offline_self_test.py
        if ($LASTEXITCODE -ne 0) { throw 'Offline preparation attempted network or failed' }
        $gui = Join-Path $root 'ZX300-Remix-Installer.exe'
        $shot = Join-Path $env:RUNNER_TEMP 'zx300-windows-gui.png'
        $guiTest = Start-Process -FilePath $gui -ArgumentList @('--ui-smoke-test', $shot) -PassThru
        if (-not $guiTest.WaitForExit(45000)) { $guiTest.Kill(); throw 'GUI smoke test timed out' }
        if ($guiTest.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $shot)) { throw 'GUI smoke test failed' }
        & .\runtime\python\python.exe -I -B -m unittest discover -s .\installer\tests -p test_windows_gui.py -v
        if ($LASTEXITCODE -ne 0) { throw 'GUI backend tests failed in embedded runtime' }
        & .\runtime\python\python.exe -I -B -m unittest discover -s .\installer\tests -p test_uninstall.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Uninstall state tests failed in embedded runtime' }
        & .\runtime\python\python.exe -I -B -m unittest discover -s .\installer\tests -p test_maintenance.py -v
        if ($LASTEXITCODE -ne 0) { throw 'Maintenance and firmware tests failed in embedded runtime' }
        & .\runtime\python\python.exe -I -B -m unittest discover -s .\installer\tests -p test_recovery.py -v
        if ($LASTEXITCODE -ne 0) { throw 'LF and transaction recovery tests failed in embedded runtime' }
        $dll = Join-Path $root 'runtime\adb\AdbWinApi.dll'
        $original = [IO.File]::ReadAllBytes($dll)
        [IO.File]::WriteAllBytes($dll, [byte[]]@(0, 1, 2))
        & $shell -NoProfile -ExecutionPolicy Bypass -File .\installer\windows\Start-Setup.ps1 -SelfTest
        if ($LASTEXITCODE -eq 0) { throw 'Tampered ADB library was accepted' }
        [IO.File]::WriteAllBytes($dll, $original)
        Move-Item -LiteralPath .\runtime\python\python.exe -Destination .\runtime\python\python.exe.disabled
        & $shell -NoProfile -ExecutionPolicy Bypass -File .\installer\windows\Start-Setup.ps1 -SelfTest
        if ($LASTEXITCODE -eq 0) { throw 'Missing embedded Python was accepted' }
        Move-Item -LiteralPath .\runtime\python\python.exe.disabled -Destination .\runtime\python\python.exe
    } finally { Pop-Location }
} finally {
    $env:PATH = $oldPath
    $env:PYTHONHOME = $oldHome
    $env:PYTHONPATH = $oldPythonPath
}
Write-Host 'Windows portable bundle integration PASS. No USB operations.'
exit 0
