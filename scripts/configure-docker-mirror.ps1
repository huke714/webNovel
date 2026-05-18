# 配置 Docker 国内镜像加速：daemon.json + compose 镜像前缀 + 预拉取
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

$mirrors = @(
    "https://docker.m.daocloud.io",
    "https://docker.1ms.run",
    "https://docker.1panel.live",
    "https://hub.rat.dev"
)
$mirrorHost = "docker.m.daocloud.io"

# --- 1. 写入 ~/.docker/daemon.json（Docker Desktop → Settings → Docker Engine 同源）---
$dockerDir = Join-Path $env:USERPROFILE ".docker"
$daemonPath = Join-Path $dockerDir "daemon.json"
if (-not (Test-Path $dockerDir)) { New-Item -ItemType Directory -Path $dockerDir -Force | Out-Null }

$existing = @{}
if (Test-Path $daemonPath) {
    try {
        $existing = Get-Content $daemonPath -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch { }
}
$merged = @{}
if ($existing) {
    $existing.PSObject.Properties | ForEach-Object { $merged[$_.Name] = $_.Value }
}
$merged["registry-mirrors"] = $mirrors
if (-not $merged.ContainsKey("builder")) {
    $merged["builder"] = @{ gc = @{ defaultKeepStorage = "20GB"; enabled = $true } }
}
if (-not $merged.ContainsKey("experimental")) { $merged["experimental"] = $false }

($merged | ConvertTo-Json -Depth 10) | Set-Content $daemonPath -Encoding UTF8
Write-Host "[OK] daemon.json -> $daemonPath" -ForegroundColor Green

# --- 2. compose 环境变量 ---
$composeEnv = Join-Path $root "infra\docker\.env"
@"
# Docker 镜像加速前缀（由 scripts/configure-docker-mirror.ps1 自动生成）
DOCKER_MIRROR=$mirrorHost
"@ | Set-Content $composeEnv -Encoding UTF8
Write-Host "[OK] compose .env -> $composeEnv" -ForegroundColor Green

# --- 3. 预拉取基础镜像（绕过 Hub 直连失败）---
$images = @(
    "$mirrorHost/library/postgres:16-alpine",
    "$mirrorHost/library/redis:7-alpine",
    "$mirrorHost/chromadb/chroma:latest"
)
foreach ($img in $images) {
    Write-Host "Pulling $img ..." -ForegroundColor Cyan
    docker pull $img
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "拉取失败: $img （可检查网络或更换镜像源）"
    }
}

# --- 4. 重启 Docker Desktop ---
$dockerExe = "${env:ProgramFiles}\Docker\Docker\Docker Desktop.exe"
if (Test-Path $dockerExe) {
    Write-Host "重启 Docker Desktop ..." -ForegroundColor Cyan
    Get-Process "Docker Desktop" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 4
    Start-Process $dockerExe
    Write-Host "等待 Docker 就绪（约 30s）..." -ForegroundColor Yellow
    Start-Sleep -Seconds 30
}

Write-Host "`n配置完成。启动基础设施:" -ForegroundColor Green
Write-Host "  cd $root\infra\docker"
Write-Host "  docker compose up -d postgres redis chroma"
