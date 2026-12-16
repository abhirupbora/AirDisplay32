@echo off
setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..") do set "REPO_ROOT=%%~fI"
set "VENV_DIR=%REPO_ROOT%\.venv"

echo === AirDisplay32 v2.0.0 Setup (Windows) ===

where python >nul 2>&1
if errorlevel 1 (
    echo Error: Python is required but was not found on PATH.
    exit /b 1
)

if not exist "%VENV_DIR%" (
    echo Creating virtual environment at "%VENV_DIR%"...
    python -m venv "%VENV_DIR%"
)

call "%VENV_DIR%\Scripts\activate.bat"

echo Upgrading pip and installing host dependencies...
python -m pip install --upgrade pip
python -m pip install -r "%REPO_ROOT%\host\requirements.txt"

echo.
echo Setup complete! Activate the environment and launch AirDisplay32:
echo   "%VENV_DIR%\Scripts\activate.bat"
echo   python "%REPO_ROOT%\host\airdisplay.py"       # Instant CLI streamer
echo   python "%REPO_ROOT%\host\airdisplay_gui.py"   # Optional Desktop GUI
endlocal
