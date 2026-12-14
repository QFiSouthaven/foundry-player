@echo off
setlocal EnableDelayedExpansion
title codexclone
cd /d "%~dp0"

REM ── 1. Find Python ────────────────────────────────────────────────
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY (
    echo [!] Python 3.9+ not found.
    echo     Install it from https://www.python.org/downloads/
    echo     IMPORTANT: tick "Add python.exe to PATH" during install.
    pause
    exit /b 1
)

REM ── 2. First-run install ─────────────────────────────────────────
%PY% -c "import codexclone" >nul 2>&1
if errorlevel 1 (
    echo [*] First run - installing codexclone...
    %PY% -m pip install -e . --quiet
    if errorlevel 1 (
        echo [!] Install failed. Trying with --user...
        %PY% -m pip install -e . --user --quiet
        if errorlevel 1 (
            echo [!] Could not install. Run manually:  %PY% -m pip install -e .
            pause
            exit /b 1
        )
    )
    echo [*] Installed.
)

REM ── 3. If arguments were given, pass them straight through ──────
REM     e.g.  start.bat exec "fix the tests"     or   start.bat doctor
if not "%~1"=="" (
    %PY% -m codexclone %*
    set "RC=!errorlevel!"
    goto :done
)

REM ── 4. No arguments: ask which folder to work in, then chat ─────
echo.
echo  ^>_ codexclone launcher
echo.
set "WORKDIR="
set /p WORKDIR="Folder to work in (Enter = this folder): "
if not defined WORKDIR set "WORKDIR=%cd%"
if not exist "%WORKDIR%" (
    echo [!] Folder not found: %WORKDIR%
    pause
    exit /b 1
)
%PY% -m codexclone --cd "%WORKDIR%"
set "RC=!errorlevel!"

:done

echo.
if not "%RC%"=="0" (
    echo [!] codexclone exited with code %RC%.
    echo     Tip: run "%PY% -m codexclone doctor" to diagnose ^(missing API key, etc.^).
)
pause
exit /b %RC%
