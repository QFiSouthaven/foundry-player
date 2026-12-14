@echo off
REM Autonomous Find → Build → Test → Sell Pipeline Launcher
REM Usage: run_pipeline.bat [full-cycle|discover|build|test|sell|status]

setlocal enabledelayedexpansion

echo ========================================
echo Client Finder - Autonomous Pipeline
echo ========================================
echo.

if "%~1"=="" (
    echo Running full pipeline cycle...
    python scripts\pipeline\orchestrator.py --full-cycle
) else (
    echo Running: %~1
    python scripts\pipeline\orchestrator.py --%~1
)

echo.
echo ========================================
echo Pipeline complete!
echo Check data/pipeline/ for results
echo ========================================
pause
