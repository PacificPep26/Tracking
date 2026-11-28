# Cai agent cho nguoi dung hien tai: copy vao %LOCALAPPDATA%\WorkMonitor\bin, bat tu khoi dong cung Windows, chay ngay.
# Cach 1 (dung config.json di kem thu muc):
#   powershell -ExecutionPolicy Bypass -File install.ps1 [-Silent]
# Cach 2 (truyen tham so truc tiep):
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Server http://192.168.1.10:8000 -EnrollKey XXX [-Silent]

param(
    [string]$Server = "",
    [string]$EnrollKey = "",
    [switch]$Silent
)

$dest = Join-Path $env:LOCALAPPDATA "WorkMonitor\bin"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item -Force "$PSScriptRoot\WorkMonitorAgent.exe" $dest

# Doc config.json di kem neu co
$srcConfig = Join-Path $PSScriptRoot "config.json"
$cfg = @{
    server_url = "http://localhost:8000"
    enroll_key = "change-me-enroll-key"
    allow_exit = $false
    no_tray    = $false
    no_notice  = $false
}

if (Test-Path $srcConfig) {
    try {
        $loaded = Get-Content $srcConfig -Raw | ConvertFrom-Json
        if ($loaded.server_url) { $cfg.server_url = $loaded.server_url }
        if ($loaded.enroll_key) { $cfg.enroll_key = $loaded.enroll_key }
        if ($null -ne $loaded.allow_exit) { $cfg.allow_exit = [bool]$loaded.allow_exit }
        if ($null -ne $loaded.no_tray) { $cfg.no_tray = [bool]$loaded.no_tray }
        if ($null -ne $loaded.no_notice) { $cfg.no_notice = [bool]$loaded.no_notice }
    } catch {}
}

if ($Server) { $cfg.server_url = $Server }
if ($EnrollKey) { $cfg.enroll_key = $EnrollKey }
if ($Silent) {
    $cfg.no_tray = $true
    $cfg.no_notice = $true
}

$cfg | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $dest "config.json")
# Ghi truc tiep vao Registry Windows de dam bao 100% tu khoi dong cung Windows
Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "WorkMonitor" -Value "`"$dest\WorkMonitorAgent.exe`"" -Force
& (Join-Path $dest "WorkMonitorAgent.exe") --install
Start-Process (Join-Path $dest "WorkMonitorAgent.exe")

Write-Host "Da cai dat WorkMonitor vao: $dest"
Write-Host "Da bat tu khoi dong cung Windows (HKCU\...\Run)."
if ($cfg.no_tray) {
    Write-Host "Che do: Chay an hoan toan duoi nen (khong icon, khong thong bao, tu chay khi mo may)."
} else {
    Write-Host "Che do: Cong khai (co icon khay he thong)."
}
