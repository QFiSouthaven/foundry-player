@echo off
setlocal
title codexclone - self-test
cd /d "%~dp0"
REM Runs the full built-in test suite. Uses a mock model - no API key,
REM no internet, and it never touches your own files.

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY (
    echo [!] Python 3.9+ not found.
    echo     Install it from https://www.python.org/downloads/
    pause
    exit /b 1
)

echo Running the self-test suite - takes under a minute...
echo.
%PY% tests\e2e_test.py
set "RC=%errorlevel%"
echo.
if "%RC%"=="0" (
    echo [OK] All tests passed. Your install is healthy.
) else (
    echo [!] Some tests failed - scroll up for the lines marked with an X.
)
pause
exit /b %RC%
