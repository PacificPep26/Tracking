@echo off
REM Build agent thanh 1 file WorkMonitorAgent.exe (chay tren Windows, Python 3.10+)
REM Build trong venv rieng: neu dung Python chung, PyInstaller keo ca torch/numpy... vao exe (~330 MB)
if not exist .venv-build python -m venv .venv-build
call .venv-build\Scripts\activate.bat
python -m pip install -q -r requirements.txt
REM --collect-all uiautomation: kem UIAutomationClient_VC140_X64.dll, thieu thi khong doc duoc ten mien trinh duyet
pyinstaller --noconfirm --onefile --noconsole --name WorkMonitorAgent ^
  --hidden-import pystray._win32 --collect-all uiautomation agent.py
copy /Y config.json dist\config.json
copy /Y install.ps1 dist\install.ps1
call deactivate
echo.
echo Xong: dist\WorkMonitorAgent.exe + dist\config.json
