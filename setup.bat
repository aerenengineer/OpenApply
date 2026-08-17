@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ====================================================
echo   OpenApply setup
echo ====================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [!] Python was not found on PATH.
    echo     Install Python 3.11+ from https://www.python.org/downloads/
    echo     and make sure "Add python.exe to PATH" is checked during install.
    echo.
    pause
    exit /b 1
)

for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [OK] Found Python %PYVER%

if not exist ".venv\Scripts\python.exe" (
    echo.
    echo [1/5] Creating virtual environment in .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [!] Failed to create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [1/5] .venv already exists - skipping creation.
)

set PYTHON=.venv\Scripts\python.exe

echo.
echo [2/5] Installing Python dependencies ...
"%PYTHON%" -m pip install --upgrade pip >nul
"%PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [!] Failed to install dependencies. See the error above.
    pause
    exit /b 1
)

echo.
echo [3/5] Installing Playwright Chromium (this can take a few minutes) ...
"%PYTHON%" -m playwright install chromium
if errorlevel 1 (
    echo [!] Playwright browser install failed - you can retry later with:
    echo         .venv\Scripts\python.exe -m playwright install chromium
)

echo.
echo [4/5] Creating local data folders (existing data is never touched) ...
if not exist "user_data" mkdir "user_data"
if not exist "user_data\resumes" mkdir "user_data\resumes"
if not exist "user_data\generated" mkdir "user_data\generated"
if not exist "user_data\exports" mkdir "user_data\exports"
if not exist "user_data\uploads" mkdir "user_data\uploads"
if not exist "user_data\logs" mkdir "user_data\logs"
if not exist "user_data\logs\screenshots\errors" mkdir "user_data\logs\screenshots\errors"

echo.
echo [5/5] Done.
echo.
echo ====================================================
echo   Setup complete.
echo.
echo   Next step:
echo       start.bat
echo.
echo   This opens http://127.0.0.1:8765 in your browser, where
echo   you'll upload your resume and get started.
echo ====================================================
echo.
pause
