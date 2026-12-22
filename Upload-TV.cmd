@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 (
  python.exe -I tools\check_tv.py --upload
) else (
  py.exe -3 -I tools\check_tv.py --upload
)
pause
