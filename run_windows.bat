@echo off
REM Sehat Sathi - one-click launcher for Windows
REM Starts the FastAPI backend (port 8000) and the Next.js frontend (port 3000)
REM in two windows, then opens http://localhost:3000 in your browser.
setlocal
cd /d "%~dp0"
title Sehat Sathi launcher

REM ---- prerequisites --------------------------------------------------------
where uv >nul 2>nul
if errorlevel 1 (
    echo [!] uv not found. Install it with:
    echo     powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    echo     then reopen this window. uv also installs the right Python for you.
    pause & exit /b 1
)
where npm >nul 2>nul
if errorlevel 1 (
    echo [!] Node.js not found. Install Node 20+ LTS from https://nodejs.org/
    pause & exit /b 1
)
if not exist "backend\.env" (
    echo [!] backend\.env is missing - it holds the database URL and API keys.
    echo     Copy it in from your private backup; it is never stored in git.
    pause & exit /b 1
)
if not exist "frontend\.env.local" (
    echo [!] frontend\.env.local is missing. Create it from frontend\.env.example.
    pause & exit /b 1
)

REM ---- stale servers ---------------------------------------------------------
REM An old server left on 8000 answers with old code and looks like a frontend bug.
netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul
if not errorlevel 1 (
    echo [!] Port 8000 is already in use - an old backend may still be running.
    echo     Close its window, or find it with: netstat -ano ^| findstr :8000
    pause & exit /b 1
)
netstat -ano | findstr /R /C:":3000 .*LISTENING" >nul
if not errorlevel 1 (
    echo [!] Port 3000 is already in use - an old frontend may still be running.
    echo     Close its window, or find it with: netstat -ano ^| findstr :3000
    pause & exit /b 1
)

REM ---- dependencies ----------------------------------------------------------
echo [*] Installing / checking backend dependencies...
pushd backend
uv sync
if errorlevel 1 ( popd & echo [!] Backend dependency install failed. & pause & exit /b 1 )
popd

if not exist "frontend\node_modules" (
    echo [*] First run: installing frontend dependencies - this takes a few minutes...
    pushd frontend
    call npm install
    if errorlevel 1 ( popd & echo [!] npm install failed. Check your internet connection. & pause & exit /b 1 )
    popd
)

REM ---- start -----------------------------------------------------------------
echo [*] Starting backend  at http://127.0.0.1:8000  (API docs: /docs)
start "Sehat Sathi - backend" /D "%~dp0backend" cmd /k uv run python -m app
echo [*] Starting frontend at http://localhost:3000
start "Sehat Sathi - frontend" /D "%~dp0frontend" cmd /k npm run dev

echo [*] Waiting for the app to come up...
set /a tries=0
:wait
set /a tries+=1
curl -s -o nul http://localhost:3000/ && curl -s -o nul http://127.0.0.1:8000/health && goto ready
if %tries% GEQ 60 (
    echo [!] Still not up after 2 minutes - check the backend and frontend windows for errors.
    pause & exit /b 1
)
timeout /t 2 /nobreak >nul
goto wait

:ready
echo [+] Sehat Sathi is running. Opening http://localhost:3000
start "" http://localhost:3000
echo.
echo     To stop: close the "backend" and "frontend" windows (or press Ctrl+C in them).
timeout /t 8 >nul
endlocal
