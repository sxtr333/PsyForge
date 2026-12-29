@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
py -3 -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto usepy
python -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto usepython
echo Install Python 3.11 or newer from https://www.python.org/downloads/
pause
exit /b 1
:usepy
py -3 -m psyforge.studio
goto finished
:usepython
python -m psyforge.studio
:finished
if errorlevel 1 pause
