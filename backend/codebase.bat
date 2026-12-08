@echo off
REM Save as UTF-8 without BOM. A leading BOM makes CMD fail on the first line.
setlocal EnableDelayedExpansion

REM ========================================
REM AUTOJOBS BACKEND (FASTAPI) - CODEBASE STATE CHECK
REM ========================================
REM Run from backend folder: double-click or run codebase.bat from this directory.
REM
REM Full pipeline steps (0-9):
REM   0  Source inventory
REM   1  pip install -e ".[dev]"
REM   2  Environment validation (.env / app.config)
REM   3  Typecheck (mypy app, if installed)
REM   4  Format check (ruff format --check .)
REM   5  Lint (ruff check .)
REM   6  Pytest (+ coverage by default; SKIP_TEST_COVERAGE=1 to skip --cov)
REM   7  Best practices (scripts\check_best_practices.py if present)
REM   8  Final format (ruff format .)
REM   9  pip check + import smoke (app.main:app)
REM
REM Optional environment variables:
REM   SKIP_CSS_INVENTORY=1     Skip step 0 source inventory
REM   SKIP_PIP_INSTALL=1       Skip step 1
REM   SKIP_CODEGEN=1           Skip step 2 environment validation
REM   SKIP_MYPY=1              Skip step 3
REM   SKIP_FORMAT_CHECK=1      Skip step 4 ruff format --check
REM   SKIP_LINT=1              Skip step 5 ruff check
REM   SKIP_TESTS=1             Skip step 6 pytest
REM   SKIP_TEST_COVERAGE=1     Step 6: pytest without --cov=app
REM   SKIP_BEST_PRACTICES=1    Skip step 7
REM   SKIP_FINAL_FORMAT=1      Skip step 8 ruff format .
REM   SKIP_BUILD=1             Skip step 9 pip check & import smoke
REM   SKIP_DEV_PROMPT=1        Skip Y/N prompt to start uvicorn dev server
REM ========================================

set "API_DIR=%~dp0"
set "ERROR_COUNT=0"
set "WARNING_COUNT=0"
set "START_TIME=%TIME%"

set "ESC="
for /f "delims=" %%A in ('powershell -NoProfile -Command "Write-Output ([char]27)" 2^>nul') do set "ESC=%%A"
set "GREEN=%ESC%[92m"
set "RED=%ESC%[91m"
set "YELLOW=%ESC%[93m"
set "BLUE=%ESC%[94m"
set "CYAN=%ESC%[96m"

goto :main

:color_echo
setlocal EnableDelayedExpansion
set "_ce_c=%~1"
set "_ce_t=x%~2"
set "_ce_t=!_ce_t:~1!"
echo !_ce_c!!_ce_t!
endlocal
goto :eof

:main
echo.
call :color_echo "%CYAN%" "========================================"
call :color_echo "%CYAN%" "  AUTOJOBS BACKEND STATE CHECK (0-9)"
call :color_echo "%CYAN%" "========================================"
echo.

if not exist "%API_DIR%app\main.py" (
    call :color_echo "%RED%" "ERROR: app\main.py not found under: %API_DIR%"
    exit /b 1
)

cd /d "%API_DIR%"
call :color_echo "%BLUE%" "Current directory: %CD%"

set "PY=python"
if not exist ".venv\Scripts\python.exe" goto :check_venv
set "PY=%CD%\.venv\Scripts\python.exe"
"%PY%" -c "import sys" 2>nul
if not errorlevel 1 (
  call :color_echo "%BLUE%" "Using .venv Python: %PY%"
  goto :py_ready
)
call :color_echo "%YELLOW%" ".venv\Scripts\python.exe failed check. Recreate: python -m venv .venv"

:check_venv
if not exist "venv\Scripts\python.exe" goto :no_venv
set "PY=%CD%\venv\Scripts\python.exe"
"%PY%" -c "import sys" 2>nul
if not errorlevel 1 (
  call :color_echo "%BLUE%" "Using venv Python: %PY%"
  goto :py_ready
)

:no_venv
set "PY=python"
call :color_echo "%YELLOW%" "No working .venv Python; using PATH python"
:py_ready
if "%PY%"=="" set "PY=python"
echo.

set "SECTION0_STATUS=SKIPPED"
set "SECTION1_STATUS=SKIPPED"
set "SECTION2_STATUS=SKIPPED"
set "SECTION3_STATUS=SKIPPED"
set "SECTION4_STATUS=SKIPPED"
set "SECTION5_STATUS=SKIPPED"
set "SECTION6_STATUS=SKIPPED"
set "SECTION7_STATUS=SKIPPED"
set "SECTION8_STATUS=SKIPPED"
set "SECTION9_STATUS=SKIPPED"

REM --- [0] Source Inventory ---
call :color_echo "%CYAN%" "[0] Source inventory..."
echo ----------------------------------------
if /i "%SKIP_CSS_INVENTORY%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_CSS_INVENTORY=1)"
  set "SECTION0_STATUS=SKIPPED"
) else (
  "%PY%" -c "import pathlib; app_py=len(list(pathlib.Path('app').rglob('*.py'))); test_py=len(list(pathlib.Path('tests').rglob('*.py'))); print(f'  app/*.py: {app_py}, tests/*.py: {test_py}')"
  if errorlevel 1 (
    set /a WARNING_COUNT+=1
    set "SECTION0_STATUS=WARNING"
  ) else (
    set "SECTION0_STATUS=PASSED"
    call :color_echo "%GREEN%" "  OK Source inventory complete"
  )
)
echo.

REM --- [1] Dependencies ---
call :color_echo "%CYAN%" "[1/9] Installing dependencies..."
echo ----------------------------------------
if /i "%SKIP_PIP_INSTALL%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_PIP_INSTALL=1)"
  set "SECTION1_STATUS=SKIPPED"
) else (
  call :color_echo "%YELLOW%" "  Running: pip install -e .[dev]"
  "%PY%" -m pip install -e ".[dev]" --quiet
  if errorlevel 1 (
    set /a ERROR_COUNT+=1
    set "SECTION1_STATUS=FAILED"
    call :color_echo "%RED%" "  X pip install failed"
    goto :summary
  )
  set "SECTION1_STATUS=PASSED"
  call :color_echo "%GREEN%" "  OK Dependencies ready"
)
echo.

REM --- [2] Environment Validation ---
call :color_echo "%CYAN%" "[2/9] Validating environment..."
echo ----------------------------------------
if /i "%SKIP_CODEGEN%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_CODEGEN=1)"
  set "SECTION2_STATUS=SKIPPED"
) else (
  if not exist ".env" (
    call :color_echo "%YELLOW%" "  ! .env not found (using defaults / .env.example)"
    set /a WARNING_COUNT+=1
    set "SECTION2_STATUS=WARNING"
  ) else (
    "%PY%" -c "from app.config import settings; print('  Loaded settings for:', settings.app_name if hasattr(settings, 'app_name') else 'AutoJobs')" 2>nul
    if errorlevel 1 (
      set /a WARNING_COUNT+=1
      set "SECTION2_STATUS=WARNING"
      call :color_echo "%YELLOW%" "  ! app.config settings check returned warning"
    ) else (
      set "SECTION2_STATUS=PASSED"
      call :color_echo "%GREEN%" "  OK Environment validated"
    )
  )
)
echo.

REM --- [3] Typecheck (mypy) ---
call :color_echo "%CYAN%" "[3/9] Running typecheck (mypy)..."
echo ----------------------------------------
if /i "%SKIP_MYPY%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_MYPY=1)"
  set "SECTION3_STATUS=SKIPPED"
) else (
  "%PY%" -m mypy --version >nul 2>&1
  if errorlevel 1 (
    call :color_echo "%BLUE%" "  mypy not installed - skipped"
    set "SECTION3_STATUS=SKIPPED"
  ) else (
    "%PY%" -m mypy app
    if errorlevel 1 (
      set /a WARNING_COUNT+=1
      set "SECTION3_STATUS=WARNING"
      call :color_echo "%YELLOW%" "  ! mypy reported type issues"
    ) else (
      set "SECTION3_STATUS=PASSED"
      call :color_echo "%GREEN%" "  OK mypy passed"
    )
  )
)
echo.

REM --- [4] Format Check ---
call :color_echo "%CYAN%" "[4/9] Checking Ruff formatting..."
echo ----------------------------------------
if /i "%SKIP_FORMAT_CHECK%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_FORMAT_CHECK=1)"
  set "SECTION4_STATUS=SKIPPED"
) else (
  "%PY%" -m ruff format --check .
  if errorlevel 1 (
    set /a WARNING_COUNT+=1
    set "SECTION4_STATUS=WARNING"
    call :color_echo "%YELLOW%" "  ! Formatting differences found (run: ruff format .)"
  ) else (
    set "SECTION4_STATUS=PASSED"
    call :color_echo "%GREEN%" "  OK Formatting clean"
  )
)
echo.

REM --- [5] Lint ---
call :color_echo "%CYAN%" "[5/9] Running Ruff lint..."
echo ----------------------------------------
if /i "%SKIP_LINT%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_LINT=1)"
  set "SECTION5_STATUS=SKIPPED"
) else (
  "%PY%" -m ruff check .
  if errorlevel 1 (
    set /a ERROR_COUNT+=1
    set "SECTION5_STATUS=FAILED"
    call :color_echo "%RED%" "  X Ruff lint failed"
  ) else (
    set "SECTION5_STATUS=PASSED"
    call :color_echo "%GREEN%" "  OK Ruff lint passed"
  )
)
echo.

REM --- [6] Pytest ---
call :color_echo "%CYAN%" "[6/9] Running Pytest..."
echo ----------------------------------------
if /i "%SKIP_TESTS%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_TESTS=1)"
  set "SECTION6_STATUS=SKIPPED"
) else (
  if /i "%SKIP_TEST_COVERAGE%"=="1" (
    "%PY%" -m pytest
  ) else (
    "%PY%" -m pytest --cov=app --cov-report=term-missing
  )
  if errorlevel 1 (
    set /a ERROR_COUNT+=1
    set "SECTION6_STATUS=FAILED"
    call :color_echo "%RED%" "  X Pytest failed"
  ) else (
    set "SECTION6_STATUS=PASSED"
    call :color_echo "%GREEN%" "  OK Pytest passed"
  )
)
echo.

REM --- [7] Best Practices ---
call :color_echo "%CYAN%" "[7/9] Checking best practices..."
echo ----------------------------------------
if /i "%SKIP_BEST_PRACTICES%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_BEST_PRACTICES=1)"
  set "SECTION7_STATUS=SKIPPED"
) else (
  if exist "scripts\check_best_practices.py" (
    "%PY%" scripts\check_best_practices.py
    if errorlevel 1 (
      set /a WARNING_COUNT+=1
      set "SECTION7_STATUS=WARNING"
      call :color_echo "%YELLOW%" "  ! Best practices script reported issues"
    ) else (
      set "SECTION7_STATUS=PASSED"
      call :color_echo "%GREEN%" "  OK Best practices passed"
    )
  ) else (
    call :color_echo "%BLUE%" "  No scripts\check_best_practices.py - skipped"
    set "SECTION7_STATUS=SKIPPED"
  )
)
echo.

REM --- [8] Final Format ---
call :color_echo "%CYAN%" "[8/9] Final format..."
echo ----------------------------------------
if /i "%SKIP_FINAL_FORMAT%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_FINAL_FORMAT=1)"
  set "SECTION8_STATUS=SKIPPED"
) else (
  "%PY%" -m ruff format .
  if errorlevel 1 (
    set /a WARNING_COUNT+=1
    set "SECTION8_STATUS=WARNING"
    call :color_echo "%YELLOW%" "  ! ruff format exited with warning"
  ) else (
    set "SECTION8_STATUS=PASSED"
    call :color_echo "%GREEN%" "  OK Final format complete"
  )
)
echo.

REM --- [9] Build / Install Integrity ---
call :color_echo "%CYAN%" "[9/9] Running pip check & import smoke..."
echo ----------------------------------------
if /i "%SKIP_BUILD%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_BUILD=1)"
  set "SECTION9_STATUS=SKIPPED"
) else (
  "%PY%" -m pip check
  if errorlevel 1 (
    set /a WARNING_COUNT+=1
    set "SECTION9_STATUS=WARNING"
    call :color_echo "%YELLOW%" "  ! pip check reported dependency issues"
  ) else (
    "%PY%" -c "from app.main import app; print('Imported:', app.title)"
    if errorlevel 1 (
      set /a ERROR_COUNT+=1
      set "SECTION9_STATUS=FAILED"
      call :color_echo "%RED%" "  X Failed to import app.main:app"
    ) else (
      set "SECTION9_STATUS=PASSED"
      call :color_echo "%GREEN%" "  OK pip check & app.main import passed"
    )
  )
)
echo.

:summary
call :color_echo "%CYAN%" "========================================"
call :color_echo "%CYAN%" "  SUMMARY"
call :color_echo "%CYAN%" "========================================"
echo   [0] Inventory      : %SECTION0_STATUS%
echo   [1] Dependencies   : %SECTION1_STATUS%
echo   [2] Env Validation : %SECTION2_STATUS%
echo   [3] Typecheck      : %SECTION3_STATUS%
echo   [4] Format Check   : %SECTION4_STATUS%
echo   [5] Ruff Lint      : %SECTION5_STATUS%
echo   [6] Pytest         : %SECTION6_STATUS%
echo   [7] Best Practices : %SECTION7_STATUS%
echo   [8] Final Format   : %SECTION8_STATUS%
echo   [9] Smoke/Pip      : %SECTION9_STATUS%
echo.
echo   Errors   : %ERROR_COUNT%
echo   Warnings : %WARNING_COUNT%
echo   Started  : %START_TIME%  Ended: %TIME%
call :color_echo "%CYAN%" "========================================"
echo.

if %ERROR_COUNT% GTR 0 (
  call :color_echo "%RED%" "Backend state check FAILED (%ERROR_COUNT% error(s))."
  exit /b 1
)

call :color_echo "%GREEN%" "Backend state check PASSED."

if /i "%SKIP_DEV_PROMPT%"=="1" exit /b 0

set /p "START_DEV=Start FastAPI dev server (uvicorn app.main:app --reload)? [y/N]: "
if /i "%START_DEV%"=="y" (
  call :color_echo "%CYAN%" "Starting uvicorn on http://127.0.0.1:8000 ..."
  "%PY%" -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
)

exit /b 0
