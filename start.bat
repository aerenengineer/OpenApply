@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set PYTHON=.venv\Scripts\python.exe
set HOST=127.0.0.1
set PORT=8765
set URL=http://%HOST%:%PORT%

if not exist "%PYTHON%" (
    echo.
    echo [!] Virtual environment not found. Run setup.bat first.
    echo.
    pause
    exit /b 1
)

rem --- Is a server already listening on 127.0.0.1:8765? If so, don't start
rem     a second one - just (re)open the browser tab.
powershell -NoProfile -Command "try { $c = New-Object System.Net.Sockets.TcpClient; $c.Connect('%HOST%', %PORT%); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 (
    echo OpenApply is already running at %URL% - opening browser.
    start "" "%URL%"
    exit /b 0
)

echo Starting OpenApply web server ...
start "OpenApply Server" "%PYTHON%" main.py web

echo Waiting for the server to come up ...
set /a TRIES=0
:waitloop
set /a TRIES+=1
powershell -NoProfile -Command "try { $c = New-Object System.Net.Sockets.TcpClient; $c.Connect('%HOST%', %PORT%); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 goto serverup
if %TRIES% GEQ 40 goto timeout
powershell -NoProfile -Command "Start-Sleep -Milliseconds 500" >nul
goto waitloop

:serverup
echo Server is up - opening %URL%
start "" "%URL%"
goto end

:timeout
echo.
echo [!] Server did not come up within 20 seconds. Check the "OpenApply Server"
echo     console window for errors, then try opening %URL% manually.
echo.

:end
echo.
echo The server is running in the "OpenApply Server" window. Close that window
echo (or press Ctrl+C in it) to stop OpenApply.
echo.
pause
