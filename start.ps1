# Knowledge Agent: one-step setup and start on Windows.
#   .\start.ps1            set up (first time) and start the web app
#   .\start.ps1 -Offline   start with saved demo data (no token needed)
# If PowerShell blocks scripts, double-click start.bat instead.
param([switch]$Offline)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# 1. Python
$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { $pyExe = "py"; $pyArgs = @("-3") } elseif (Get-Command python -ErrorAction SilentlyContinue) { $pyExe = "python"; $pyArgs = @() }
else { Write-Host "Python 3.10+ is not installed. Get it from https://www.python.org/downloads/ (tick 'Add to PATH')." -ForegroundColor Red; exit 1 }

# 2. Virtual environment + packages (only the first time, or when requirements change)
$venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    Write-Host "Creating .venv ..." -ForegroundColor Cyan
    & $pyExe @pyArgs -m venv .venv
}
$stamp = Join-Path $PSScriptRoot ".venv\.installed"
if (-not (Test-Path $stamp) -or (Get-Item requirements-dev.txt).LastWriteTime -gt (Get-Item $stamp).LastWriteTime -or (Get-Item requirements.txt).LastWriteTime -gt (Get-Item $stamp).LastWriteTime) {
    Write-Host "Installing packages ..." -ForegroundColor Cyan
    & $venvPy -m pip install --quiet --upgrade pip
    & $venvPy -m pip install --quiet -r requirements-dev.txt
    New-Item -ItemType File -Force $stamp | Out-Null
}

if ($Offline) {
    $env:KA_OFFLINE = "1"
    Write-Host "Offline mode: answers come from saved Confluence pages." -ForegroundColor Yellow
} else {
    # 3. .env with your Confluence email and token (you type the token yourself; it never leaves this PC)
    if (-not (Test-Path ".env")) {
        Copy-Item ".env.example" ".env"
        Write-Host "Created .env. Fill in CONFLUENCE_EMAIL and CONFLUENCE_API_TOKEN, save, close Notepad." -ForegroundColor Yellow
        Start-Process notepad.exe ".env" -Wait
    }
    # 4. Connection check
    & $venvPy server.py --check
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Fix .env (or run .\start.ps1 -Offline to try the demo data)." -ForegroundColor Red
        exit 1
    }
}

# 5. Start and open the browser
$port = 8000
$line = Select-String -Path ".env" -Pattern "^\s*PORT\s*=\s*(\d+)" -ErrorAction SilentlyContinue
if ($line) { $port = [int]$line.Matches[0].Groups[1].Value }
Start-Job { Start-Sleep 2; Start-Process "http://localhost:$using:port" } | Out-Null
& $venvPy server.py
