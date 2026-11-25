@echo off
rem Double-click to set up and start the Knowledge Agent (works even when PowerShell scripts are blocked).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
pause
