@echo off
setlocal

set "DIR=%~dp0"
set "PYTHON_CMD="

where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
  if %errorlevel%==0 set "PYTHON_CMD=py -3"
)

if "%PYTHON_CMD%"=="" (
  where python >nul 2>nul
  if %errorlevel%==0 (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
    if %errorlevel%==0 set "PYTHON_CMD=python"
  )
)

if "%PYTHON_CMD%"=="" (
  where python3 >nul 2>nul
  if %errorlevel%==0 (
    python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
    if %errorlevel%==0 set "PYTHON_CMD=python3"
  )
)

if "%PYTHON_CMD%"=="" (
  echo Python 3.8 or newer is required to run the dashboard.
  echo Download it from https://www.python.org/downloads/ and check "Add Python to PATH".
  echo.
  pause
  exit /b 1
)

%PYTHON_CMD% "%DIR%scripts\stand.py" dashboard %*
if errorlevel 1 (
  echo.
  pause
  exit /b %errorlevel%
)
