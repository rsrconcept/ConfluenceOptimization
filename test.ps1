# Run the harness: unit/integration tests + answer-quality evals.
#   .\test.ps1          offline (saved Confluence data, no token needed) - what CI runs
#   .\test.ps1 -Live    evals against your real Confluence (uses .env)
param([switch]$Live)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { Write-Host "Run .\start.ps1 once first (it creates .venv)." -ForegroundColor Red; exit 1 }

$env:KA_OFFLINE = "1"
& $venvPy -m pytest -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if ($Live) { Remove-Item Env:KA_OFFLINE; & $venvPy -m evals.run }
else { & $venvPy -m evals.run --offline }
exit $LASTEXITCODE
