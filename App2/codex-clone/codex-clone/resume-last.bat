@echo off
title codexclone - continue last session
REM Reopens your most recent session (from any folder) and continues the chat.
call "%~dp0start.bat" resume --last --all
