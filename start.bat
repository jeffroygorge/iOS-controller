@echo off
setlocal
title PadBridge Server (8 Players)
cd /d "%~dp0"

set "REPO=jeffroygorge/iOS-controller"
set "BRANCH=main"

:: 0. Close any previously running PadBridge server so updates apply cleanly
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' -and $_.CommandLine -match 'server\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

:: 1. Auto-update from GitHub (fails safely if offline)
if exist ".git" (
    where git >nul 2>&1
    if not errorlevel 1 (
        echo [1/4] Pulling latest updates from GitHub...
        git pull --ff-only
    )
) else (
    echo [1/4] Checking GitHub ^(%REPO%^) for updates...
    curl -fsSL --connect-timeout 3 --max-time 8 "https://raw.githubusercontent.com/%REPO%/%BRANCH%/server.py" -o "server.py.tmp" 2>nul && move /y "server.py.tmp" "server.py" >nul
    curl -fsSL --connect-timeout 3 --max-time 8 "https://raw.githubusercontent.com/%REPO%/%BRANCH%/index.html" -o "index.html.tmp" 2>nul && move /y "index.html.tmp" "index.html" >nul
    if exist "server.py.tmp" del "server.py.tmp" >nul 2>&1
    if exist "index.html.tmp" del "index.html.tmp" >nul 2>&1
)

if not exist "server.py" (
    echo [ERROR] server.py was not found in this folder.
    echo Make sure start.bat, server.py, and index.html are all in the same folder.
    pause
    exit /b 1
)

:: 2. Locate a real python.exe (skipping Windows Store alias stub)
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
    echo [2/4] Python not found. Installing Python 3.12 via winget...
    where winget >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] winget is not available. Install Python 3 from https://www.python.org/downloads/
        echo Check "Add python.exe to PATH" during installation.
        pause
        exit /b 1
    )
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [ERROR] Python installation failed. Try installing manually from python.org.
        pause
        exit /b 1
    )
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
        set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    ) else (
        for /f "delims=" %%I in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set "PY=%%I"
    )
    if not defined PY (
        echo.
        echo Python finished installing! Close this window and double-click start.bat again.
        pause
        exit /b 0
    )
)

:: 3. Check and install Python packages (pinning vgamepad==0.1.0 to avoid broken 0.2.0 wheel)
"%PY%" -c "import aiohttp, vgamepad, qrcode" >nul 2>&1
if errorlevel 1 (
    echo [3/4] Installing required packages ^(aiohttp, vgamepad 0.1.0, qrcode^)...
    echo       NOTE: If a ViGEmBus driver installer pops up ^(check your taskbar^), click through to finish it.
    "%PY%" -m pip install --upgrade pip
    "%PY%" -m pip install aiohttp qrcode
    "%PY%" -m pip install --force-reinstall --no-cache-dir vgamepad==0.1.0
    "%PY%" -c "import aiohttp, vgamepad, qrcode" >nul 2>&1
    if errorlevel 1 (
        echo.
        echo [ERROR] Package installation failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
)

:: 4. Check and add Windows Firewall rule (Private & Public LAN only)
netsh advfirewall firewall show rule name="PadBridge-8080-LAN" >nul 2>&1
if errorlevel 1 (
    echo [4/4] Adding Windows Firewall rule for port 8080 ^(Private ^& Public LAN^)...
    echo       Click "Yes" on the Windows Administrator prompt.
    powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile -Command New-NetFirewallRule -DisplayName PadBridge-8080-LAN -Direction Inbound -Protocol TCP -LocalPort 8080 -Profile Private,Public -RemoteAddress LocalSubnet -Action Allow'"
)

:: 5. Launch PadBridge and open the PC Host Dashboard
echo.
echo Launching PadBridge ^(up to 8 players, plug-on-connect^)...
start "" /b cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:8080/host"
"%PY%" server.py --max-players 8

if errorlevel 1 (
    echo.
    echo PadBridge stopped with an error.
    echo If it mentioned ViGEmBus, reinstall vgamepad or run the ViGEmBus installer manually.
    pause
)
