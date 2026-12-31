@echo off
cd /d "%~dp0"
where docker >nul 2>nul
if %errorlevel%==0 (
  docker compose up -d --build
  if errorlevel 1 (
    echo.
    echo Docker is installed but could not start. Open Docker Desktop, wait until it is running, then try again.
    pause
    exit /b 1
  )
  goto show
)
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto nopython
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto nopython
)
echo Running without Docker. Keep this window open. Close it to stop.
call :address
start "" http://localhost:8000
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log
pause
exit /b

:show
call :address
start "" http://localhost:8000
pause
exit /b

:address
echo.
echo This computer:   http://localhost:8000
echo Phone or tablet on the same Wi-Fi, try:
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do for /f "tokens=*" %%b in ("%%a") do echo   http://%%b:8000
echo.
exit /b

:nopython
echo Python was not found or packages failed to install. Install Docker Desktop or Python 3.13, then try again.
pause
exit /b 1
