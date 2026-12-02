@echo off
rem Designer33 launcher -> tools\scripts\selfcheck.py (logic lives in Python; this only finds Python).
rem Everything is in ONE block: cmd parses it at once, so the update script can replace this file mid-run.
(
  chcp 65001 >nul
  call "%~dp0..\..\tools\runtime\py.cmd" "%~dp0..\..\tools\scripts\selfcheck.py" %*
  if errorlevel 1 (echo. & pause & exit /b 1)
  echo. & pause & exit /b 0
)
