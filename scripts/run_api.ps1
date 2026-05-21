$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$env:PYTHONPATH = @(
    "$root\packages\shared",
    "$root\packages\prompts",
    "$root\packages\model-router",
    "$root\apps\api"
) -join ";"
$env:MODEL_CONFIG_PATH = "$root\config\models.yaml"
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        if ($_ -match '^\s*([^#][^=]+)=(.*)$') {
            [System.Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), "Process")
        }
    }
}
$apiPort = 4441
Get-NetTCPConnection -LocalPort $apiPort -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique |
    ForEach-Object {
        if ($_ -and $_ -ne 0) {
            $proc = Get-Process -Id $_ -ErrorAction SilentlyContinue
            if ($proc) {
                Write-Host "Stopping $($proc.ProcessName) (PID $_) on port $apiPort..."
                Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue
            }
        }
    }
Start-Sleep -Seconds 1

Set-Location "$root\apps\api"
py -3.11 -m uvicorn app.main:app --reload --host 0.0.0.0 --port $apiPort
