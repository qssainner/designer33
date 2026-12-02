@echo off
rem Designer33 runtime: find (or offer to install) Python, then run the given script.
rem Whole body is one block so the file can be replaced by an update while running.
(
  setlocal
  set "PYTHONUTF8=1"
  set "PYTHONIOENCODING=utf-8"
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0python.ps1" %*
  exit /b
)
