@echo off
title codexclone - help
REM Shows every command codexclone supports (for the curious).
echo.
echo  ^>_ codexclone - all commands
echo.
echo  Double-clickable launchers in this folder:
echo    start.bat              chat with the agent (main entry)
echo    resume-last.bat        continue your most recent session
echo    resume.bat             pick an older session to continue
echo    do-task.bat            run one task and exit
echo    review-my-changes.bat  code-review uncommitted changes (needs git)
echo    settings.bat           open the config file (model/provider)
echo    setup-api-key.bat      store an API key (not needed for Ollama)
echo    remove-api-key.bat     delete the stored key
echo    doctor.bat             diagnose problems
echo    run-tests.bat          check the install is healthy
echo    mcp-server.bat         let other apps use codexclone as a tool
echo    reinstall.bat          repair a broken install
echo    uninstall.bat          remove codexclone
echo.
echo  Full command-line reference follows...
echo.
call "%~dp0start.bat" --help
