@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "disc=%~dp0Mad Dog McCree (USA).zip"
if not "%~1"=="" set "disc=%~f1"
pushd "%~dp0" || exit /b 1
if not exist "%disc%" goto no_disc
if not exist "prebuilt\MadDogMcCree.sfc" goto no_rom
set "pythoncmd=py -3"
if defined VIRTUAL_ENV set "pythoncmd=python"
if defined CONDA_PREFIX set "pythoncmd=python"
%pythoncmd% -V >nul 2>&1
if errorlevel 1 set "pythoncmd=python"
if exist ".venv-converter\Scripts\python.exe" set "pythoncmd=.venv-converter\Scripts\python.exe"
%pythoncmd% -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 goto no_python
%pythoncmd% -c "import numpy; from PIL import Image, ImageDraw" >nul 2>&1
if not errorlevel 1 goto convert
echo Installing converter dependencies in a local virtual environment...
if exist ".venv-converter\Scripts\python.exe" goto install
%pythoncmd% -m venv .venv-converter
if errorlevel 1 goto failed
:install
set "pythoncmd=.venv-converter\Scripts\python.exe"
%pythoncmd% -m pip install -r requirements.txt
if errorlevel 1 goto failed
:convert
%pythoncmd% -u tools\build_game.py "%disc%" --rom prebuilt\MadDogMcCree.sfc --output distribution --cache cache
if errorlevel 1 goto failed
echo Copy all game files from distribution to your game folder.
popd
if not defined MD_NO_PAUSE pause
exit /b 0
:no_disc
echo Drag your original PC CD ZIP, BIN, CUE, ISO or folder onto ConvertMovies.cmd.
goto failed
:no_rom
echo Download the separate ROM and put MadDogMcCree.sfc in prebuilt.
goto failed
:no_python
echo Install Python 3.10 or newer with pip and venv first.
:failed
echo Conversion failed. Read the error above.
popd
if not defined MD_NO_PAUSE pause
exit /b 1
