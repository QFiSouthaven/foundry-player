@echo off
title Foundry - Quick Harness Launcher
cd /d "%~dp0"

REM Thin wrapper around the unified launcher (run.bat).
REM Sends the task straight to the Harness (App5), bypassing Supervisor routing.
REM Usage: start-harness.bat "your task here"
call run.bat --quick %*
