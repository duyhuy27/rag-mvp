@echo off
REM Team Brain CLI Dashboard Launcher (Windows)
REM Auto-starts Docker containers and launches the interactive dashboard.

setlocal enabledelayedexpansion

echo team Brain Command Center Launcher
echo ======================================
echo.

REM Check if Docker is running
docker info >nul 2>&1
if %errorlevel% neq 0 (
    echo X Docker is not running.
    echo    Please start Docker Desktop and try again.
    exit /b 1
)

echo / Docker is running

REM Start containers if not already running
echo.
echo $ Starting Team Brain containers...
docker-compose up -d

REM Wait for API health check
echo.
echo @ Waiting for API to be ready...
set MAX_ATTEMPTS=30
set ATTEMPT=0

:wait_loop
curl -sf http://localhost:8000/health >nul 2>&1
if %errorlevel% equ 0 goto :api_ready

set /a ATTEMPT+=1
if %ATTEMPT% geq %MAX_ATTEMPTS% (
    echo X API failed to start after %MAX_ATTEMPTS% seconds
    echo    Check logs: docker-compose logs api
    exit /b 1
)

timeout /t 1 /nobreak >nul
goto :wait_loop

:api_ready
echo / API is ready
echo.

REM Launch dashboard inside container
echo team Launching Team Brain Dashboard...
echo ======================================
echo.

docker exec -it team-brain-api python scripts/setup_brain.py

echo.
echo Dashboard session ended.
