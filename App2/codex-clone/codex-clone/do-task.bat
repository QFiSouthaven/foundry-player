@echo off
setlocal
title codexclone - one-shot task
REM Runs a single task non-interactively and exits (exec mode).
echo.
echo  ^>_ codexclone - run one task and exit
echo.
set "TASK="
set /p TASK="What should the agent do? "
if not defined TASK (
    echo [!] No task given.
    pause
    exit /b 1
)
set "WORKDIR="
set /p WORKDIR="Folder to work in (Enter = this folder): "
if not defined WORKDIR set "WORKDIR=%~dp0"
if "%WORKDIR:~-1%"=="\" set "WORKDIR=%WORKDIR:~0,-1%"
if not exist "%WORKDIR%" (
    echo [!] Folder not found: %WORKDIR%
    pause
    exit /b 1
)
call "%~dp0start.bat" exec --cd "%WORKDIR%" --skip-git-repo-check "%TASK%"
