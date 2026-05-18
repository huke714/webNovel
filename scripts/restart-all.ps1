# 一键停止并重启：Docker + API + Worker + Next.js
param(
    [switch]$SkipDocker,
    [switch]$SkipWorker
)

$ErrorActionPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot

function Write-Step([string]$msg) {
    Write-Host ""
    Write-Host "==> $msg" -ForegroundColor Cyan
}

function Stop-ListenPort([int]$Port) {
    $pids = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($procId in $pids) {
        if (-not $procId -or $procId -eq 0) { continue }
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        if ($proc) {
            Write-Host "  停止端口 $Port : $($proc.ProcessName) (PID $procId)"
            Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        }
    }
}

function Stop-CeleryWorkers {
    Get-CimInstance Win32_Process -Filter "name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'celery\s+-A\s+worker' } |
        ForEach-Object {
            Write-Host "  停止 Celery (PID $($_.ProcessId))"
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
}

Write-Host ""
Write-Host "webNovel 一键重启" -ForegroundColor Yellow
Write-Host "项目目录: $Root"

Write-Step "停止现有服务"
Stop-ListenPort 8000
Stop-ListenPort 3000
Stop-CeleryWorkers
Start-Sleep -Seconds 2

if (-not $SkipDocker) {
    Write-Step "启动 Docker（Postgres / Redis / Chroma）"
    $composeDir = Join-Path $Root "infra\docker"
    if (-not (Test-Path $composeDir)) {
        Write-Host "  未找到 infra\docker，跳过 Docker" -ForegroundColor Yellow
    } else {
        Push-Location $composeDir
        docker compose up -d postgres redis chroma 2>&1 | ForEach-Object { Write-Host "  $_" }
        Pop-Location
        Start-Sleep -Seconds 2
    }
}

Write-Step "在新窗口启动 API / Worker / 前端"
$apiScript = Join-Path $Root "scripts\run_api.ps1"
$workerScript = Join-Path $Root "scripts\run_worker.ps1"

Start-Process powershell -ArgumentList @(
    "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass",
    "-File", $apiScript
) -WorkingDirectory $Root -WindowStyle Normal

if (-not $SkipWorker) {
    Start-Sleep -Milliseconds 500
    Start-Process powershell -ArgumentList @(
        "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", $workerScript
    ) -WorkingDirectory $Root -WindowStyle Normal
}

Start-Sleep -Milliseconds 500
Start-Process powershell -ArgumentList @(
    "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass",
    "-Command", "Set-Location '$Root'; npm run dev:web"
) -WorkingDirectory $Root -WindowStyle Normal

Write-Host ""
Write-Host "已启动（请查看新开的 3 个 PowerShell 窗口）：" -ForegroundColor Green
Write-Host "  前端  http://localhost:3000"
Write-Host "  API   http://localhost:8000/docs"
if (-not $SkipWorker) {
    Write-Host "  Worker  Celery（异步任务）"
}
Write-Host ""
Write-Host "可选参数: -SkipDocker 不启 Docker  |  -SkipWorker 不启 Celery" -ForegroundColor DarkGray
