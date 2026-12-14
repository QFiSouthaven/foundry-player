@echo off
title Foundry Harness - Self Test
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
    echo === Agent harness self-test ===
    py -3 harness.py --selftest
    echo.
    echo === MCP server self-test ===
    py -3 mcp_server.py --selftest
    goto end
)
echo === Agent harness self-test ===
python harness.py --selftest
echo.
echo === MCP server self-test ===
python mcp_server.py --selftest
:end
pause
