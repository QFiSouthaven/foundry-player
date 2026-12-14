@echo off
title codexclone - MCP server
REM Runs codexclone as an MCP server so OTHER apps (e.g. Claude) can use it
REM as a tool. Leave this window open while the other app is connected.
REM Note: this window will look idle - that is normal for a server.
echo.
echo  ^>_ codexclone MCP server - press Ctrl+C to stop
echo.
call "%~dp0start.bat" mcp-server
