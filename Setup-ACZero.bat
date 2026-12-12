@echo off
rem Double-click to build Ace Combat Zero from your own disc image.
rem See docs/SETUP.md.  Asks before installing anything.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\setup\setup_windows.ps1" %*
echo.
pause
