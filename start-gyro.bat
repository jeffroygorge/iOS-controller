@echo off
setlocal
title PadBridge Server (Gyro HTTPS Mode)
cd /d "%~dp0"

:: 0. Close any previously running PadBridge server or cloudflared tunnel
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { ($_.Name -match 'python' -and $_.CommandLine -match 'server\.py') -or $_.Name -match 'cloudflared' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

:: 0.5 Auto-update server.py and index.html from GitHub (skips silently if offline)
echo Checking for PadBridge updates...
set "REPO_RAW=https://raw.githubusercontent.com/jeffroygorge/iOS-controller/main"
curl -fsSL --max-time 5 "%REPO_RAW%/server.py" -o "%~dp0server.py.tmp" >nul 2>&1
if not errorlevel 1 if exist "%~dp0server.py.tmp" move /y "%~dp0server.py.tmp" "%~dp0server.py" >nul 2>&1
if exist "%~dp0server.py.tmp" del "%~dp0server.py.tmp" >nul 2>&1
curl -fsSL --max-time 5 "%REPO_RAW%/index.html" -o "%~dp0index.html.tmp" >nul 2>&1
if not errorlevel 1 if exist "%~dp0index.html.tmp" move /y "%~dp0index.html.tmp" "%~dp0index.html" >nul 2>&1
if exist "%~dp0index.html.tmp" del "%~dp0index.html.tmp" >nul 2>&1

if not exist "server.py" (
    echo [ERROR] server.py was not found in this folder.
    pause
    exit /b 1
)

:: 1. Locate Python
set "PY="
for /f "delims=" %%I in ('python -c "import sys; print(sys.executable)" 2^>nul') do set "PY=%%I"
if not defined PY (
    for /f "delims=" %%I in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set "PY=%%I"
)
if not defined PY (
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
        set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    )
)
if not defined PY (
    echo [ERROR] Python not found. Run start.bat once first to install Python and packages.
    pause
    exit /b 1
)

:: 2. Locate or download cloudflared.exe (one-time, free, no account needed)
set "CF="
if exist "%~dp0cloudflared.exe" set "CF=%~dp0cloudflared.exe"
if not defined CF (
    for /f "delims=" %%I in ('where cloudflared 2^>nul') do set "CF=%%I"
)
if not defined CF (
    echo [1/3] Downloading cloudflared.exe for free HTTPS Gyro Tunnel...
    curl -fsSL -L "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -o "%~dp0cloudflared.exe"
    if errorlevel 1 (
        echo [ERROR] Failed to download cloudflared.exe. Check your internet connection.
        pause
        exit /b 1
    )
    set "CF=%~dp0cloudflared.exe"
)

:: 3. Start Cloudflare Quick Tunnel in background and capture its HTTPS URL
echo [2/3] Starting Cloudflare Quick Tunnel ^(HTTPS^)...
if exist "%~dp0cf_tunnel.log" del "%~dp0cf_tunnel.log" >nul 2>&1
start "" /b cmd /c ""%CF%" tunnel --no-autoupdate --protocol quic --url http://localhost:8080 > "%~dp0cf_tunnel.log" 2>&1"

set "CF_URL="
for /f "delims=" %%U in ('powershell -NoProfile -Command "$u=''; for($i=0;$i -lt 30;$i++){ if(Test-Path 'cf_tunnel.log'){ $c=Get-Content 'cf_tunnel.log' -Raw -ErrorAction SilentlyContinue; if($c -match 'https://[a-z0-9.-]+\.trycloudflare\.com'){ $u=$Matches[0]; break } }; Start-Sleep -Milliseconds 500 }; Write-Output $u"') do set "CF_URL=%%U"

if not defined CF_URL (
    echo [ERROR] Timed out waiting for Cloudflare Quick Tunnel URL.
    echo Check cf_tunnel.log for details.
    pause
    exit /b 1
)

echo [3/3] Tunnel ready: %CF_URL%
echo.
echo Launching PadBridge in HTTPS Gyro Mode...
echo Scan the QR code on http://localhost:8080/host with your iPhone!
start "" /b cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:8080/host"
"%PY%" server.py --max-players 8 --url "%CF_URL%"

:: Cleanup tunnel when server exits
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'cloudflared' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
