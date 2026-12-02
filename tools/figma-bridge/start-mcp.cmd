@echo off
rem WorkBuddy connector entry (Windows): find Node 18+ every time, then start the canvas-bridge MCP.
rem Node path is never written into mcp.json, so WorkBuddy upgrades do not break it (WB-13).
rem stdout is reserved for the MCP protocol; all messages go to stderr.
setlocal EnableExtensions DisableDelayedExpansion
set "DIR=%~dp0"
set "NODE="
if defined DESIGNER33_NODE call :try "%DESIGNER33_NODE%"
if not defined NODE for /f "delims=" %%n in ('where node 2^>nul') do if not defined NODE call :try "%%n"
if not defined NODE call :try "%ProgramFiles%\nodejs\node.exe"
set "WBN=%USERPROFILE%\.workbuddy\binaries\node\versions"
if not defined NODE if exist "%WBN%" for /f "delims=" %%d in ('dir /b /ad /o-n "%WBN%" 2^>nul') do (
  if not defined NODE call :try "%WBN%\%%d\node.exe"
  if not defined NODE call :try "%WBN%\%%d\bin\node.exe"
)
if not defined NODE (
  1>&2 echo [figma-bridge] Node 18+ not found. Open WorkBuddy once, then double-click "WorkBuddy .cmd" in the package root again. See WB-13.
  exit /b 1
)
"%NODE%" "%DIR%relay\bin\cli.js" mcp
exit /b %ERRORLEVEL%

:try
if not exist "%~1" goto :eof
"%~1" -e "process.exit(+process.versions.node.split('.')[0]>=18?0:1)" >nul 2>&1 && set "NODE=%~1"
goto :eof
