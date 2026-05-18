# WebNovel 一键安装脚本（Windows / Python 3.11）
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path | Split-Path -Parent

Write-Host "==> Python 依赖 (3.11)" -ForegroundColor Cyan
Set-Location $root
py -3.11 -m pip install -r requirements-full.txt

Write-Host "==> 前端依赖" -ForegroundColor Cyan
npm install

Write-Host "==> Docker 基础设施" -ForegroundColor Cyan
Set-Location "$root\infra\docker"
docker compose up -d postgres redis chroma
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker 启动失败：请确认 Docker Desktop 已运行，且能访问 Docker Hub（或配置镜像加速）。" -ForegroundColor Yellow
    Write-Host "可稍后手动执行: cd infra\docker && docker compose up -d" -ForegroundColor Yellow
} else {
    Write-Host "等待数据库就绪..." -ForegroundColor Gray
    Start-Sleep -Seconds 8
    Set-Location "$root\apps\api"
    $env:DATABASE_URL_SYNC = "postgresql://webnovel:webnovel@localhost:5432/webnovel"
    $env:PYTHONPATH = @(
        "$root\packages\shared",
        "$root\packages\prompts",
        "$root\packages\model-router",
        "$root\apps\api"
    ) -join ";"
    py -3.11 -m alembic upgrade head
    py -3.11 scripts/seed.py
}

Write-Host "`n安装完成。启动方式:" -ForegroundColor Green
Write-Host "  API:    .\scripts\run_api.ps1"
Write-Host "  Worker: .\scripts\run_worker.ps1"
Write-Host "  Web:    npm run dev:web"
