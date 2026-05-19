$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
Write-Host "Starting Next.js (npm run dev:web)..." -ForegroundColor Cyan
npm run dev:web
