@echo off
setlocal
title codexclone - review my changes
REM Reviews the uncommitted changes in a project folder (needs git).
echo.
echo  ^>_ codexclone - review uncommitted changes
echo.
set "WORKDIR="
set /p WORKDIR="Project folder to review (Enter = this folder): "
if not defined WORKDIR set "WORKDIR=%~dp0"
if "%WORKDIR:~-1%"=="\" set "WORKDIR=%WORKDIR:~0,-1%"
if not exist "%WORKDIR%" (
    echo [!] Folder not found: %WORKDIR%
    pause
    exit /b 1
)
call "%~dp0start.bat" review --cd "%WORKDIR%" uncommitted
