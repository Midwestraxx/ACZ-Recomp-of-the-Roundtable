@echo off
rem Plays Ace Combat Zero while recording its VU1 graphics programs.  Play through
rem the slow scenes, then close the game normally: the files are only written then.
rem A copy of each session is kept under build\vu_captures (derived from the game's
rem code: never share or commit it).
cd /d "%~dp0.."
tasklist /fi "imagename eq aczero.exe" | find /i "aczero.exe" >nul && (
    echo The game is already running. Close it first, then run this again.
    pause
    exit /b 1
)
if exist out\vu_programs\manifest.json del out\vu_programs\manifest.json
set PS2_VU_CENSUS=1
echo Capture is ON. Close the game normally when you are done.
start "" /wait "%CD%\AceCombatZero.exe"
if not exist out\vu_programs\manifest.json (
    echo.
    echo NOTHING WAS CAPTURED. The game may not have closed normally.
    pause
    exit /b 1
)
set "KEEP=build\vu_captures\%RANDOM%%RANDOM%"
xcopy /i /q /y out\vu_programs "%KEEP%" >nul
echo.
echo Capture saved in %KEEP%
pause
