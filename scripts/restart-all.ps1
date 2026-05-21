# Restart: Docker + API + Worker + Next.js
param(
    [switch]$SkipDocker,
    [switch]$SkipWorker
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot

function Write-Step([string]$msg) {
    Write-Host ""
    Write-Host "==> $msg" -ForegroundColor Cyan
}

function Stop-ListenPort([int]$Port) {
    $pids = @()
    try {
        $pids = @(
            Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop |
                Select-Object -ExpandProperty OwningProcess -Unique
        )
    }
    catch {
        $pids = @(
            netstat -ano |
                Select-String ":\s*$Port\s+.*LISTENING" |
                ForEach-Object {
                    if ($_.Line -match '\s+(\d+)\s*$') { [int]$matches[1] }
                } |
                Select-Object -Unique
        )
    }
    foreach ($procId in $pids) {
        if (-not $procId -or $procId -eq 0) { continue }
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        if ($proc) {
            Write-Host "  Stop port $Port : $($proc.ProcessName) (PID $procId)"
            Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        }
    }
}

function Stop-CeleryWorkers {
    Get-CimInstance Win32_Process -Filter "name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match "celery\s+-A\s+worker" } |
        ForEach-Object {
            Write-Host "  Stop Celery PID $($_.ProcessId)"
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
}

Write-Host ""
Write-Host "webNovel restart" -ForegroundColor Yellow
Write-Host "Root: $Root"

Write-Step "Stop services on 4441 / 4440"
Stop-ListenPort 4441
Stop-ListenPort 4440
Stop-CeleryWorkers
Start-Sleep -Seconds 2

if (-not $SkipDocker) {
    Write-Step "Docker: postgres redis chroma"
    $composeDir = Join-Path $Root "infra\docker"
    if (-not (Test-Path $composeDir)) {
        Write-Host "  Skip: infra\docker not found" -ForegroundColor Yellow
    }
    else {
        Push-Location $composeDir
        $dockerOut = docker compose up -d postgres redis chroma 2>&1
        $dockerOut | ForEach-Object { Write-Host "  $_" }
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  Docker failed. Is Docker Desktop running?" -ForegroundColor Red
        }
        Pop-Location
        Start-Sleep -Seconds 2
    }
}

Write-Step "Start API / Worker / Web in new windows"
$apiScript = Join-Path $Root "scripts\run_api.ps1"
$workerScript = Join-Path $Root "scripts\run_worker.ps1"
$webScript = Join-Path $Root "scripts\start-web.ps1"

foreach ($path in @($apiScript, $workerScript, $webScript)) {
    if (-not (Test-Path $path)) {
        Write-Host "Missing: $path" -ForegroundColor Red
        exit 1
    }
}

$psArgs = @("-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File")

Start-Process powershell.exe -ArgumentList ($psArgs + $apiScript) -WorkingDirectory $Root

if (-not $SkipWorker) {
    Start-Sleep -Milliseconds 400
    Start-Process powershell.exe -ArgumentList ($psArgs + $workerScript) -WorkingDirectory $Root
}

Start-Sleep -Milliseconds 400
Start-Process powershell.exe -ArgumentList ($psArgs + $webScript) -WorkingDirectory $Root

Write-Host ""
Write-Host "Started. Check 3 PowerShell windows:" -ForegroundColor Green
Write-Host "  Web   http://localhost:4440"
Write-Host "  API   http://localhost:4441/docs"
if (-not $SkipWorker) {
    Write-Host "  Worker (Celery)"
}
Write-Host ""
Write-Host "Flags: -SkipDocker  -SkipWorker" -ForegroundColor DarkGray
exit 0
