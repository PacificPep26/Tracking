@echo off
chcp 65001 >nul
echo ====================================================
echo   DANG CAI DAT WORKMONITOR AGENT (CHAY AN TU DONG)
echo ====================================================
powershell -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Silent
echo.
echo Cai dat hoan tat! Ung dung da duoc cai vao may va tu khoi dong cung Windows.
timeout /t 3 >nul
