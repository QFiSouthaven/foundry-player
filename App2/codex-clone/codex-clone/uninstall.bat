@echo off
setlocal
title codexclone - uninstall
cd /d "%~dp0"
REM Removes the codexclone package. Your sessions/config stay on disk;
REM delete this folder afterwards if you want everything gone.

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY (
    echo [!] Python not found - nothing to uninstall.
    pause
    exit /b 0
)

set "SURE="
set /p SURE="Really uninstall codexclone? [y/N]: "
if /i not "%SURE%"=="y" (
    echo Cancelled.
    pause
    exit /b 0
)
%PY% -m pip uninstall -y codexclone
echo.
echo [OK] Uninstalled. To remove sessions/config too, delete the
echo      .codexclone folder in your user profile, then this folder.
pause
