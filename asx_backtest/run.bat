@echo off
setlocal

cd /d "%~dp0"

set "PYTHON_EXE=.env\Scripts\python.exe"
set "DB_PATH=outputs\live\live_results.sqlite"
set "PORT=8050"
set "HOST=127.0.0.1"
set "MAX_TRIALS=10000"
set "MAX_RUNTIME_SECONDS=3600"
set "DASHBOARD_EQUITY_POINTS=150"

echo.
echo ASX 200-Day MA Random Backtest with A200 Benchmark
echo ==========================
echo Project: %CD%
echo Database: %DB_PATH%
echo Dashboard: http://%HOST%:%PORT%
echo Max trials: %MAX_TRIALS%
echo Max runtime seconds: %MAX_RUNTIME_SECONDS%
echo.

if not exist "%PYTHON_EXE%" (
    echo Creating local Python environment in .env ...
    python -m venv .env
    if errorlevel 1 (
        echo Failed to create .env. Make sure Python is installed and available on PATH.
        pause
        exit /b 1
    )
)

echo Installing/updating requirements in .env ...
"%PYTHON_EXE%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Failed to install requirements.
    pause
    exit /b 1
)

if not exist "outputs\live" mkdir "outputs\live"

echo Starting dashboard in a separate window ...
start "ASX Backtest Dashboard" "%PYTHON_EXE%" web\dashboard_app.py --db "%DB_PATH%" --host "%HOST%" --port "%PORT%"

echo Waiting for dashboard to start ...
timeout /t 5 /nobreak >nul
start "" "http://%HOST%:%PORT%"

echo.
echo Starting random search. Close this window to stop the runner.
echo The dashboard window will stay open separately.
echo.

"%PYTHON_EXE%" run_random_search.py --db "%DB_PATH%" --max-trials %MAX_TRIALS% --max-runtime-seconds %MAX_RUNTIME_SECONDS% --dashboard-equity-points %DASHBOARD_EQUITY_POINTS%

echo.
echo Random search finished.
pause
