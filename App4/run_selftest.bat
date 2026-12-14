@echo off
title Foundry Conductor - Self Test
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
    echo === Conductor pipeline self-test ===
    py -3 conductor.py --selftest
    echo.
    echo === Conductor MCP server self-test ===
    py -3 mcp_server.py --selftest
    goto end
)
echo === Conductor pipeline self-test ===
python conductor.py --selftest
echo.
echo === Conductor MCP server self-test ===
python mcp_server.py --selftest
:end
pause
