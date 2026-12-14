@echo off
title Foundry Conductor - Submit a mission
cd /d "%~dp0"
set /p goal="What should the mission accomplish? "
if "%goal%"=="" (
    echo Nothing entered - no mission queued.
    pause
    exit /b 1
)
where python >nul 2>nul
if %errorlevel% neq 0 (
    py -3 --version >nul 2>nul
    if %errorlevel% neq 0 (
        echo Python was not found. Install it from https://www.python.org/downloads/
        echo IMPORTANT: tick "Add python.exe to PATH" during install.
        pause
        exit /b 1
    )
    py -3 conductor.py --submit "%goal%"
    goto end
)
python conductor.py --submit "%goal%"
:end
pause
