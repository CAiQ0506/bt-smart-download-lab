$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$linuxProject = (wsl.exe wslpath -a -u $projectRoot).Trim()
if (-not $linuxProject.StartsWith('/mnt/')) { throw '无法解析 WSL 项目路径' }
$launchArguments = "--cd `"$linuxProject`" bash scripts/start_platform.sh"
Start-Process -FilePath 'wsl.exe' -ArgumentList $launchArguments -WindowStyle Hidden
$launchDeadline = [DateTime]::UtcNow.AddSeconds(35)
$platformReady = $false
do {
    try {
        $serviceState = Invoke-RestMethod -Uri 'http://127.0.0.1:8870/api/health' -TimeoutSec 1
        if ($serviceState.status -eq 'ok') { $platformReady = $true; break }
    } catch { Start-Sleep -Milliseconds 250 }
} while ([DateTime]::UtcNow -lt $launchDeadline)
if (-not $platformReady) { throw '实验平台启动未完成，请在 WSL 中运行 bash scripts/start_platform.sh 查看原因。' }
Start-Process 'http://127.0.0.1:8870'
