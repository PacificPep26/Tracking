@echo off
chcp 65001 >nul
echo Dang go cai dat WorkMonitorAgent...
powershell -ExecutionPolicy Bypass -Command "Stop-Process -Name WorkMonitorAgent -Force -ErrorAction SilentlyContinue; if (Test-Path \"$env:LOCALAPPDATA\WorkMonitor\bin\WorkMonitorAgent.exe\") { & \"$env:LOCALAPPDATA\WorkMonitor\bin\WorkMonitorAgent.exe\" --uninstall }; Remove-Item -Recurse -Force \"$env:LOCALAPPDATA\WorkMonitor\" -ErrorAction SilentlyContinue; Write-Host 'Da go cai dat WorkMonitor hoan toan.'"
pause
