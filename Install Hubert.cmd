@echo off
rem Installs Hubert on this PC. Nothing else is needed: if Python is missing it is
rem installed automatically (per-user, no admin), then the hub is copied to
rem %USERPROFILE%\.hubert, set to start with Windows, and hooked into Claude Code.
setlocal
set "PY="
set "PYDIR=%LOCALAPPDATA%\Programs\Python\Python312"
call :try py -3
if not defined PY call :try python
if not defined PY call :try "%PYDIR%\python.exe"
if not defined PY (
  echo Python is not on this PC yet. Installing it now - one time, about a minute...
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
  call :try "%PYDIR%\python.exe"
)
if not defined PY (
  echo.
  echo Could not set up Python automatically. Install Python 3 from python.org,
  echo then double-click this file again.
  pause
  exit /b 1
)
%PY% "%~dp0install.py" --hooks
echo.
pause
exit /b 0

:try
%* -c "import tkinter" >nul 2>nul && set "PY=%*"
exit /b 0
