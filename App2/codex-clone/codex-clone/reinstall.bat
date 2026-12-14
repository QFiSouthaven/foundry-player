@echo off
setlocal
title codexclone - repair install
cd /d "%~dp0"
REM Force-reinstalls codexclone from this folder. Use when things break.

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY (
    echo [!] Python 3.9+ not found.
    echo     Install it from https://www.python.org/downloads/
    pause
    exit /b 1
)

echo Reinstalling codexclone from this folder...
%PY% -m pip install -e . --force-reinstall --quiet
if errorlevel 1 (
    echo [!] Install failed. Trying with --user...
    %PY% -m pip install -e . --user --force-reinstall --quiet
    if errorlevel 1 (
        echo [!] Could not install. Ask for help with this command:
        echo     %PY% -m pip install -e .
        pause
        exit /b 1
    )
)
echo.
%PY% -m codexclone --version
echo [OK] Reinstalled.
pause
