$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$env:PYTHONPATH = @(
    "$root\packages\shared",
    "$root\packages\prompts",
    "$root\packages\model-router",
    "$root\apps\api",
    "$root\apps\worker"
) -join ";"
Set-Location "$root\apps\worker"
py -3.11 -m celery -A worker.celery_app worker --loglevel=info --pool=solo
