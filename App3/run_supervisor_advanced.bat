@echo off
REM Foundry Supervisor Advanced - Direct integration with all three systems
REM Usage:
REM   run_supervisor_advanced.bat --task "your task here"
REM   run_supervisor_advanced.bat --queue
REM   run_supervisor_advanced.bat --status
REM   run_supervisor_advanced.bat --demo

python "%~dp0supervisor_advanced.py" %*
