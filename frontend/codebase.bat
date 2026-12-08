@echo off
REM Save as UTF-8 without BOM. A leading BOM makes CMD fail on the first line.
setlocal EnableDelayedExpansion

REM ========================================
REM AUTOJOBS FRONTEND (NEXT.JS) - CODEBASE STATE CHECK
REM ========================================
REM Run from frontend folder: double-click or run codebase.bat from this directory.
REM
REM Full pipeline steps (0-9):
REM   0  CSS / source inventory (scripts\css-inventory.mjs if present)
REM   1  npm install + clean (.next or clean:all)
REM   2  Codegen / env check (codegen script if present, else .env check)
REM   3  Typecheck (npm run typecheck)
REM   4  Prettier check (format:check script if present)
REM   5  Lint (npm run lint)
REM   6  Unit tests (npm run test)
REM   7  Best practices (scripts\check-best-practices.mjs if present)
REM   8  Final format (format script if present)
REM   9  Production build (npm run build)
REM
REM Optional environment variables:
REM   SKIP_CSS_INVENTORY=1   Skip step 0
REM   SKIP_CLEAN_INSTALL=1   Skip step 1 npm install + clean
REM   SKIP_CODEGEN=1         Skip step 2
REM   SKIP_TYPECHECK=1       Skip step 3 tsc --noEmit
REM   SKIP_PRETTIER=1        Skip step 4
REM   SKIP_LINT=1            Skip step 5 eslint .
REM   SKIP_TESTS=1           Skip step 6 vitest run
REM   SKIP_BEST_PRACTICES=1  Skip step 7
REM   SKIP_FINAL_FORMAT=1    Skip step 8
REM   SKIP_BUILD=1           Skip step 9 next build
REM   SKIP_DEV_PROMPT=1      Skip Y/N prompt to start npm run dev
REM ========================================

set "APP_DIR=%~dp0"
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

:has_npm_script
set "HAS_NPM_SCRIPT=0"
findstr /C:"\"!NPM_SCRIPT!\":" "package.json" >nul 2>&1
if not errorlevel 1 set "HAS_NPM_SCRIPT=1"
goto :eof

:main
echo.
call :color_echo "%CYAN%" "========================================"
call :color_echo "%CYAN%" "  AUTOJOBS FRONTEND STATE CHECK (0-9)"
call :color_echo "%CYAN%" "========================================"
echo.

if not exist "%APP_DIR%package.json" (
    call :color_echo "%RED%" "ERROR: package.json not found under: %APP_DIR%"
    exit /b 1
)

cd /d "%APP_DIR%"
call :color_echo "%BLUE%" "Current directory: %CD%"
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

REM --- [0] CSS / Source Inventory ---
call :color_echo "%CYAN%" "[0] CSS / source inventory..."
echo ----------------------------------------
if /i "%SKIP_CSS_INVENTORY%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_CSS_INVENTORY=1)"
  set "SECTION0_STATUS=SKIPPED"
) else (
  if exist "scripts\css-inventory.mjs" (
    call node scripts\css-inventory.mjs
    if errorlevel 1 (
      set /a WARNING_COUNT+=1
      set "SECTION0_STATUS=WARNING"
      call :color_echo "%YELLOW%" "  ! CSS inventory exited with warning"
    ) else (
      set "SECTION0_STATUS=PASSED"
      call :color_echo "%GREEN%" "  OK CSS inventory complete"
    )
  ) else (
    call :color_echo "%BLUE%" "  No scripts\css-inventory.mjs - skipped"
    set "SECTION0_STATUS=SKIPPED"
  )
)
echo.

REM --- [1] Clean & Install ---
call :color_echo "%CYAN%" "[1/9] Cleaning and installing..."
echo ----------------------------------------
if /i "%SKIP_CLEAN_INSTALL%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_CLEAN_INSTALL=1)"
  set "SECTION1_STATUS=SKIPPED"
) else (
  call :color_echo "%YELLOW%" "  Running: npm install"
  call npm install
  if errorlevel 1 (
    set /a ERROR_COUNT+=1
    set "SECTION1_STATUS=FAILED"
    call :color_echo "%RED%" "  X npm install failed"
    goto :summary
  )
  set "NPM_SCRIPT=clean:all"
  call :has_npm_script
  if "!HAS_NPM_SCRIPT!"=="1" (
    call npm run clean:all
  ) else (
    if exist ".next" rmdir /s /q ".next" 2>nul
  )
  set "SECTION1_STATUS=PASSED"
  call :color_echo "%GREEN%" "  OK Dependencies installed"
)
echo.

REM --- [2] Codegen / Env Check ---
call :color_echo "%CYAN%" "[2/9] Codegen & environment check..."
echo ----------------------------------------
if /i "%SKIP_CODEGEN%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_CODEGEN=1)"
  set "SECTION2_STATUS=SKIPPED"
) else (
  set "NPM_SCRIPT=codegen"
  call :has_npm_script
  if "!HAS_NPM_SCRIPT!"=="1" (
    call npm run codegen
    if errorlevel 1 (
      set /a WARNING_COUNT+=1
      set "SECTION2_STATUS=WARNING"
      call :color_echo "%YELLOW%" "  ! codegen exited with warning"
    ) else (
      set "SECTION2_STATUS=PASSED"
      call :color_echo "%GREEN%" "  OK Codegen passed"
    )
  ) else (
    call :color_echo "%BLUE%" "  No codegen script - skipped"
    set "SECTION2_STATUS=SKIPPED"
  )
)
echo.

REM --- [3] Typecheck ---
call :color_echo "%CYAN%" "[3/9] Running TypeScript typecheck..."
echo ----------------------------------------
if /i "%SKIP_TYPECHECK%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_TYPECHECK=1)"
  set "SECTION3_STATUS=SKIPPED"
) else (
  call npm run typecheck
  if errorlevel 1 (
    set /a ERROR_COUNT+=1
    set "SECTION3_STATUS=FAILED"
    call :color_echo "%RED%" "  X Typecheck failed"
  ) else (
    set "SECTION3_STATUS=PASSED"
    call :color_echo "%GREEN%" "  OK Typecheck passed"
  )
)
echo.

REM --- [4] Prettier Check ---
call :color_echo "%CYAN%" "[4/9] Checking Prettier formatting..."
echo ----------------------------------------
if /i "%SKIP_PRETTIER%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_PRETTIER=1)"
  set "SECTION4_STATUS=SKIPPED"
) else (
  set "NPM_SCRIPT=format:check"
  call :has_npm_script
  if "!HAS_NPM_SCRIPT!"=="1" (
    call npm run format:check
    if errorlevel 1 (
      set /a WARNING_COUNT+=1
      set "SECTION4_STATUS=WARNING"
      call :color_echo "%YELLOW%" "  ! Prettier check reported formatting diffs"
    ) else (
      set "SECTION4_STATUS=PASSED"
      call :color_echo "%GREEN%" "  OK Prettier clean"
    )
  ) else (
    call :color_echo "%BLUE%" "  No format:check script - skipped"
    set "SECTION4_STATUS=SKIPPED"
  )
)
echo.

REM --- [5] Lint ---
call :color_echo "%CYAN%" "[5/9] Running ESLint..."
echo ----------------------------------------
if /i "%SKIP_LINT%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_LINT=1)"
  set "SECTION5_STATUS=SKIPPED"
) else (
  call npm run lint
  if errorlevel 1 (
    set /a ERROR_COUNT+=1
    set "SECTION5_STATUS=FAILED"
    call :color_echo "%RED%" "  X Lint failed"
  ) else (
    set "SECTION5_STATUS=PASSED"
    call :color_echo "%GREEN%" "  OK Lint passed"
  )
)
echo.

REM --- [6] Unit Tests ---
call :color_echo "%CYAN%" "[6/9] Running Vitest unit tests..."
echo ----------------------------------------
if /i "%SKIP_TESTS%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_TESTS=1)"
  set "SECTION6_STATUS=SKIPPED"
) else (
  call npm run test
  if errorlevel 1 (
    set /a ERROR_COUNT+=1
    set "SECTION6_STATUS=FAILED"
    call :color_echo "%RED%" "  X Unit tests failed"
  ) else (
    set "SECTION6_STATUS=PASSED"
    call :color_echo "%GREEN%" "  OK Unit tests passed"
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
  if exist "scripts\check-best-practices.mjs" (
    call node scripts\check-best-practices.mjs
    if errorlevel 1 (
      set /a WARNING_COUNT+=1
      set "SECTION7_STATUS=WARNING"
      call :color_echo "%YELLOW%" "  ! Best practices script reported issues"
    ) else (
      set "SECTION7_STATUS=PASSED"
      call :color_echo "%GREEN%" "  OK Best practices passed"
    )
  ) else (
    call :color_echo "%BLUE%" "  No scripts\check-best-practices.mjs - skipped"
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
  set "NPM_SCRIPT=format"
  call :has_npm_script
  if "!HAS_NPM_SCRIPT!"=="1" (
    call npm run format
    if errorlevel 1 (
      set /a WARNING_COUNT+=1
      set "SECTION8_STATUS=WARNING"
    ) else (
      set "SECTION8_STATUS=PASSED"
      call :color_echo "%GREEN%" "  OK Final format complete"
    )
  ) else (
    call :color_echo "%BLUE%" "  No format script - skipped"
    set "SECTION8_STATUS=SKIPPED"
  )
)
echo.

REM --- [9] Build ---
call :color_echo "%CYAN%" "[9/9] Running Next.js production build..."
echo ----------------------------------------
if /i "%SKIP_BUILD%"=="1" (
  call :color_echo "%YELLOW%" "  Skipped (SKIP_BUILD=1)"
  set "SECTION9_STATUS=SKIPPED"
) else (
  if "%BACKEND_URL%"=="" set "ALLOW_LOCAL_BACKEND_BUILD=true"
  call npm run build
  if errorlevel 1 (
    set /a ERROR_COUNT+=1
    set "SECTION9_STATUS=FAILED"
    call :color_echo "%RED%" "  X Build failed"
  ) else (
    set "SECTION9_STATUS=PASSED"
    call :color_echo "%GREEN%" "  OK Build passed"
  )
)
echo.

:summary
call :color_echo "%CYAN%" "========================================"
call :color_echo "%CYAN%" "  SUMMARY"
call :color_echo "%CYAN%" "========================================"
echo   [0] Inventory      : %SECTION0_STATUS%
echo   [1] Dependencies   : %SECTION1_STATUS%
echo   [2] Codegen/Env    : %SECTION2_STATUS%
echo   [3] Typecheck      : %SECTION3_STATUS%
echo   [4] Prettier       : %SECTION4_STATUS%
echo   [5] Lint           : %SECTION5_STATUS%
echo   [6] Unit Tests     : %SECTION6_STATUS%
echo   [7] Best Practices : %SECTION7_STATUS%
echo   [8] Final Format   : %SECTION8_STATUS%
echo   [9] Build          : %SECTION9_STATUS%
echo.
echo   Errors   : %ERROR_COUNT%
echo   Warnings : %WARNING_COUNT%
echo   Started  : %START_TIME%  Ended: %TIME%
call :color_echo "%CYAN%" "========================================"
echo.

if %ERROR_COUNT% GTR 0 (
  call :color_echo "%RED%" "Frontend state check FAILED (%ERROR_COUNT% error(s))."
  exit /b 1
)

call :color_echo "%GREEN%" "Frontend state check PASSED."

if /i "%SKIP_DEV_PROMPT%"=="1" exit /b 0

set /p "START_DEV=Start Next.js dev server (npm run dev)? [y/N]: "
if /i "%START_DEV%"=="y" (
  call :color_echo "%CYAN%" "Starting Next.js dev server..."
  call npm run dev
)

exit /b 0
