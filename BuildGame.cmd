@echo off
setlocal DisableDelayedExpansion
set "SOURCE_DISC=%~f1"
if not defined SOURCE_DISC set "SOURCE_DISC=%~dp0Mad Dog McCree (USA).zip"
if not exist "%SOURCE_DISC%" (
    echo Drag your Mad Dog McCree PC CD ZIP onto BuildGame.cmd.
    goto fail
)
where wsl.exe >nul 2>nul || goto missing
set "WSLENV=SOURCE_DISC/p:%WSLENV%"
wsl.exe --cd "%~dp0." --exec bash tools/build_wsl.sh
if errorlevel 1 goto fail
echo Copy the game files from distribution to the SD card.
pause
exit /b 0
:missing
echo Install WSL with a Linux distribution first. See README.md.
:fail
echo Build failed. Read the error above.
pause
exit /b 1
