@echo off
rem Starts the game from a terminal, with the log in aczero_log.txt.
rem Build first with scripts\build_zero.ps1.
rem
rem   scripts\play_zero.bat "C:\path\to\Ace Combat Zero.iso"
rem
rem The disc image is the first argument, or the ACZERO_ISO environment variable.
rem (For a double-click start, use AceCombatZero.exe and disc_path.txt instead.)
setlocal
cd /d "%~dp0.."
if not "%~1"=="" set "ACZERO_ISO=%~1"
if "%ACZERO_ISO%"=="" (
    echo Give the path of your own Ace Combat Zero disc image or disc folder:
    echo   scripts\play_zero.bat "C:\path\to\game.iso"
    exit /b 1
)
"build\zero\aczero.exe" --data generated-zero --disc "%ACZERO_ISO%" --watchdog 0 2> aczero_log.txt
