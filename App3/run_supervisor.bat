@echo off
REM Foundry Supervisor - Run all three systems together
REM Usage:
REM   run_supervisor.bat --task "your task here"
REM   run_supervisor.bat --queue
REM   run_supervisor.bat --status

python "%~dp0supervisor.py" %*
