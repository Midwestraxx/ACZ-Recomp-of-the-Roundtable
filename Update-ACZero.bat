@echo off
rem Double-click to get the newest release and rebuild the game with it.
rem See docs/SETUP.md, "Updating".  The game's own Update button runs this too.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\setup\update_windows.ps1" %*
