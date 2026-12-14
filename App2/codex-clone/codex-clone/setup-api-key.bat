@echo off
title codexclone - set up API key
REM Stores an API key for your configured provider (openai / openrouter / etc).
REM Not needed for local models (ollama / lmstudio) - those are free and keyless.
echo.
echo  ^>_ codexclone - store an API key
echo.
echo  You'll be asked to paste your API key. It is saved locally for
echo  the provider set in your config (see settings.bat).
echo  Using Ollama or LM Studio? You don't need a key - just close this.
echo.
call "%~dp0start.bat" login --with-api-key
