@echo off
setlocal EnableExtensions
title Arknights IS7 (BlackFlow) Originium Ingot Auto-Farmer
cd /d "%~dp0"

set "VENV_DIR=%~dp0.venv-win"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "DEPS_MARKER=%VENV_DIR%\.deps_ok"

if exist "%VENV_PY%" if exist "%DEPS_MARKER%" goto :run

echo ============================================================
echo   First-time Windows setup for IS7 Auto-Invest (No WSL)
echo ============================================================

set "SYS_PY="
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 set "SYS_PY=py -3"

if "%SYS_PY%"=="" (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if not errorlevel 1 set "SYS_PY=python"
)

if "%SYS_PY%"=="" (
    echo [!] Python 3.10+ was not found on this Windows PC.
    where winget >nul 2>&1
    if not errorlevel 1 (
        choice /C YN /M "Install Python 3.12 automatically via winget now"
        if not "%ERRORLEVEL%"=="1" goto :no_python
        echo [*] Installing Python 3.12 via winget...
        winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
        if errorlevel 1 (
            echo [ERROR] winget installation failed or was cancelled.
            goto :no_python
        )
        echo.
        echo [OK] Python installed! Please close and double-click start_farm.bat again.
        pause
        exit /b 0
    )
    goto :no_python
)

if not exist "%VENV_PY%" (
    echo [*] Creating virtual environment in .venv-win ...
    %SYS_PY% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [ERROR] Failed to create .venv-win.
        pause
        exit /b 1
    )
)

echo [*] Installing dependencies (maafw==6.0.0, numpy) ...
"%VENV_PY%" -m pip install --upgrade pip
"%VENV_PY%" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo [ERROR] Failed to install requirements.txt. Check your internet connection and try again.
    pause
    exit /b 1
)
echo ok > "%DEPS_MARKER%"
echo [OK] Setup complete!
echo.

:run
"%VENV_PY%" "%~dp0main.py" %*
set "EXIT_CODE=%ERRORLEVEL%"
echo.
echo [IS7 Farmer exited with code %EXIT_CODE%]
pause
exit /b %EXIT_CODE%

:no_python
echo.
echo Please install Python 3.10+ from https://www.python.org/downloads/
echo (Remember to check "Add python.exe to PATH"), then run start_farm.bat again.
pause
exit /b 1
