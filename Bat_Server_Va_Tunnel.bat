@echo off
chcp 65001 >nul
title WorkMonitor Server + Cloudflare HTTPS Tunnel
echo ======================================================================
echo    KHOI DONG WORKMONITOR SERVER VA CLOUDFLARE HTTPS TUNNEL
echo ======================================================================
echo.
echo 1. Dang khoi dong Server tren cong 8000...
start /b cmd /c "cd /d d:\victor\Tracking\workmonitor\server && uvicorn app.main:app --host 0.0.0.0 --port 8000"
timeout /t 3 >nul

echo 2. Dang ket noi Cloudflare HTTPS Tunnel toan cau...
echo.
echo Link truy cap toan cau: https://bugs-refined-kirk-transmitted.trycloudflare.com
echo Link truy cap noi bo:  http://localhost:8000
echo.
echo ======================================================================
echo Cua so nay can duoc mo de duy tri ket noi cho may con qua Internet.
echo ======================================================================
d:\victor\Tracking\cloudflared.exe tunnel --url http://localhost:8000
pause
