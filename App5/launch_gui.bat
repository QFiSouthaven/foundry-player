@echo off
title Foundry - Graphical Launcher
cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel% neq 0 (
    py -3 --version >nul 2>nul
    if %errorlevel% neq 0 (
        echo Python was not found. Install it from https://www.python.org/downloads/
        echo IMPORTANT: tick "Add python.exe to PATH" during install.
        pause
        exit /b 1
    )
    py -3w foundry_gui.pyw
) else (
    pythonw foundry_gui.pyw
)
