@echo off
setlocal EnableExtensions
 title Nexora Studio - Agency OS
cd /d "%~dp0"

echo.
echo  ================================================
echo          NEXORA STUDIO  /  MODERN AGENCY OS
echo  ================================================
echo.

set "PYTHON="
where py >nul 2>nul
if not errorlevel 1 (
    py -3 --version >nul 2>nul
    if not errorlevel 1 set "PYTHON=py -3"
)
if not defined PYTHON if exist "%LOCALAPPDATA%\Programs\Python\Python399\python3\python.exe" set "PYTHON="%LOCALAPPDATA%\Programs\Python\Python399\python3\python.exe""
if not defined PYTHON (
    where python >nul 2>nul
    if not errorlevel 1 set "PYTHON=python"
)
if not defined PYTHON (
    echo ERROR: Python 3 was not found.
    echo Install Python 3.9 or newer, then run this file again.
    pause
    exit /b 1
)

if not exist ".nexora-secret" (
    powershell -NoProfile -Command "[guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')" > ".nexora-secret"
)
set /p "SESSION_SECRET="<".nexora-secret"
set "SESSION_SECRET=%SESSION_SECRET%"
set /p "ADMIN_PASSWORD=Create your admin password: "
if "%ADMIN_PASSWORD%"=="" (
    echo ERROR: Admin password cannot be blank.
    pause
    exit /b 1
)
set /p "WHATSAPP_NUMBER=WhatsApp number with country code, digits only (optional): "
set "HOST=127.0.0.1"
set "PORT=8000"

echo.
echo Starting Nexora Studio...
echo Public website: http://localhost:8000
echo Admin:          http://localhost:8000/admin
echo Client portal:  http://localhost:8000/portal
echo Employee login: http://localhost:8000/staff
echo.
echo Keep this window open. Press Ctrl+C to stop the server.
echo.
start "" http://localhost:8000
%PYTHON% server.py

echo.
echo Nexora Studio has stopped.
pause
