@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 (
  python.exe -I desktop\companion.py
) else (
  py.exe -3 -I desktop\companion.py
)
if errorlevel 1 (
  echo Check that Windows Python 3.10 or later is installed.
  pause
)
