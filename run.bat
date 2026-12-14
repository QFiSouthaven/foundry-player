@echo off
title Foundry - Unified Agent Launcher
cd /d "%~dp0"

REM Foundry Unified Launcher v2
REM Single entry point for the entire Foundry ecosystem.
REM Auto-routes tasks to the right system:
REM   --gui          -> Graphical launcher (no terminal needed)
REM   --task "..."   -> Run a single auto-routed task
REM   --quick "..."  -> Bypass routing, go straight to Harness (fastest)
REM   --queue        -> Process all queued tasks
REM   --status       -> Show queue + memory summary
REM   --selftest     -> Run full system self-test

where python >nul 2>nul
if %errorlevel% neq 0 (
    py -3 --version >nul 2>nul
    if %errorlevel% neq 0 (
        echo Python was not found. Install it from https://www.python.org/downloads/
        echo IMPORTANT: tick "Add python.exe to PATH" during install.
        pause
        exit /b 1
    )
    set PY=py -3
) else (
    set PY=python
)

set ARGS=%*

REM GUI mode
echo %ARGS% | findstr /C:"--gui" >nul && goto gui

REM Quick mode (direct to Harness, no routing overhead)
echo %ARGS% | findstr /C:"--quick" >nul && goto quick

REM Self-test
echo %ARGS% | findstr /C:"--selftest" >nul && goto selftest

REM Status
echo %ARGS% | findstr /C:"--status" >nul && goto status

REM Queue
echo %ARGS% | findstr /C:"--queue" >nul && goto queue

REM Task mode (auto-routed via Supervisor)
echo %ARGS% | findstr /C:"--task" >nul && goto task

REM No args = show help
goto help

:gui
%PY% App5\foundry_gui.pyw
goto end

:quick
for /f "tokens=2,* delims= " %%a in ("%ARGS%") do set TASK=%%b
if "%TASK%"=="" (
    echo Error: --quick requires a value. Usage: run.bat --quick "your task here"
    pause
    exit /b 1
)
echo Running quick task (direct to Harness): %TASK%
echo.
%PY% App5\harness.py --task "%TASK%" --yes
goto end

:selftest
echo === Full Foundry Self-Test ===
echo.
echo --- Harness self-test ---
%PY% App5\harness.py --selftest
echo.
echo --- Conductor self-test ---
%PY% App4\conductor.py --selftest
echo.
echo --- MCP server self-test ---
%PY% App5\mcp_server.py --selftest
goto end

:status
%PY% App3\supervisor.py --status
goto end

:queue
%PY% App3\supervisor.py --queue
goto end

:task
for /f "tokens=2,* delims= " %%a in ("%ARGS%") do set TASK=%%b
if "%TASK%"=="" (
    echo Error: --task requires a value. Usage: run.bat --task "your task here"
    pause
    exit /b 1
)
echo Running auto-routed task: %TASK%
echo.
%PY% App3\supervisor.py --task "%TASK%"
goto end

:help
echo.
echo ========================================
echo   Foundry Unified Agent Launcher v2
echo ========================================
echo.
echo Usage:
echo   run.bat --gui              Launch graphical interface (no terminal)
echo   run.bat --quick "task"     Run task directly via Harness (fastest)
echo   run.bat --task "task"      Auto-route to best system
echo   run.bat --queue            Process all queued tasks
echo   run.bat --status           Show queue + memory summary
echo   run.bat --selftest         Run full system self-test
echo.
echo Routing:
echo   Quick tasks (file ops, web fetch) -> use --quick for direct Harness access
echo   Batch/verified missions          -> use --task (routes to Conductor)
echo   Deep coding work                  -> use --task (routes to Codex Clone)
echo.

:end
pause
