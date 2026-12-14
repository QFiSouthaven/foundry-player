@echo off
setlocal
title codexclone - settings
cd /d "%~dp0"
REM Opens your config file (model, provider, sandbox) in Notepad.

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY (
    echo [!] Python not found. Run start.bat first.
    pause
    exit /b 1
)

set "CFG="
for /f "delims=" %%i in ('%PY% -c "from codexclone.config import config_path; print(config_path())" 2^>nul') do set "CFG=%%i"
if not defined CFG (
    echo [!] codexclone is not installed yet. Run start.bat once first.
    pause
    exit /b 1
)

echo.
echo  Opening: %CFG%
echo.
echo  Common settings:
echo    model = "gpt-5.5"                     which model to use
echo    model_provider = "openai"             openai / openrouter / ollama / lmstudio
echo    sandbox_mode = "workspace-write"      read-only / workspace-write / danger-full-access
echo.
echo  Free local setup example:  model_provider = "ollama"  +  model = "qwen3:8b"
echo.
start "" notepad "%CFG%"
