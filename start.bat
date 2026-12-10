@echo off
setlocal EnableExtensions EnableDelayedExpansion
title AutoJobs v1 Platform Launcher

:: Get absolute project directory
set "PROJECT_DIR=%~dp0"
cd /d "%PROJECT_DIR%"

echo ========================================================
echo          AutoJobs v1 - 24/7 Career Monitor Launcher
echo ========================================================
echo.

call :ENSURE_ENV_FILES

echo Select startup option:
echo   [1]  Start Full Stack (FastAPI + Celery Worker + Beat + Frontend) [Default]
echo   [2]  Start Backend Services (FastAPI API + Celery Worker + Beat)
echo   [3]  Start FastAPI API Server Only (http://127.0.0.1:8000)
echo   [4]  Start Celery Worker + Beat Only (monitor,process,notify,forge)
echo   [5]  Start Frontend Only (Next.js on http://localhost:3000)
echo   [6]  Docker Compose up -d (quick start, no rebuild)
echo   [7]  Docker full stack (build + start all containers + seed admin)
echo   [8]  Docker update stack from [7] (rebuild + recreate, keep data)
echo   [9]  Hybrid: DB+Redis in Docker, API+Worker+Beat+Frontend in CMD
echo   [10] Docker clean rebuild (down + build --no-cache + up -d)
echo   [11] Start Backend API + Frontend only (uvicorn + npm run dev)
echo   [12] Seed Admin, Settings, Resume and Starter Companies (NVIDIA/Google)
echo   [13] Docker redeploy Frontend only (rebuild + recreate frontend container)
echo   [14] ResumeForge Full Stack (docs\ResumeForge-main: Go API :8080 + Next.js :3001)
echo   [15] ResumeForge Backend Only (docs\ResumeForge-main: Go API on :8080)
echo   [16] ResumeForge Frontend Only (docs\ResumeForge-main: Next.js on :3001)
echo   [17] Local CMD Full Stack (API + Worker + Beat + Frontend, uses .env)
echo   [18] Local CMD Full Stack (API + Frontend, uses .env)
echo.
set /p CHOICE="Enter choice (1-18, press Enter for 1): "

if "%CHOICE%"=="" set CHOICE=1

if "%CHOICE%"=="1" goto START_ALL
if "%CHOICE%"=="2" goto START_BACKEND_FULL
if "%CHOICE%"=="3" goto START_FASTAPI_ONLY
if "%CHOICE%"=="4" goto START_CELERY_ONLY
if "%CHOICE%"=="5" goto START_FRONTEND
if "%CHOICE%"=="6" goto START_DOCKER_QUICK
if "%CHOICE%"=="7" goto START_DOCKER_FULL
if "%CHOICE%"=="8" goto START_DOCKER_UPDATE
if "%CHOICE%"=="9" goto START_HYBRID
if "%CHOICE%"=="10" goto START_DOCKER_CLEAN
if "%CHOICE%"=="11" goto START_API_AND_FRONTEND
if "%CHOICE%"=="12" goto RUN_SEED_ONLY
if "%CHOICE%"=="13" goto REDEPLOY_DOCKER_FRONTEND
if "%CHOICE%"=="14" goto START_RESUMEFORGE_ALL
if "%CHOICE%"=="15" goto START_RESUMEFORGE_BACKEND
if "%CHOICE%"=="16" goto START_RESUMEFORGE_FRONTEND
if "%CHOICE%"=="17" goto START_CMD_FULL_ENV
if "%CHOICE%"=="18" goto START_CMD_API_FRONTEND_ENV

echo Invalid choice. Starting full stack by default...
goto START_ALL

:START_ALL
echo.
echo [1/4] Launching Backend FastAPI Server...
call :LAUNCH_FASTAPI
echo.
echo [2/4] Launching Celery Worker (monitor,process,notify,forge)...
call :LAUNCH_CELERY
echo.
echo [3/4] Launching Celery Beat Scheduler...
call :LAUNCH_BEAT
echo.
echo [4/4] Launching Frontend Next.js App...
call :LAUNCH_FRONTEND
goto DISPLAY_INFO

:START_CMD_FULL_ENV
echo.
echo ========================================================
echo   [17] Local CMD Full Stack (uses backend\.env)
echo ========================================================
echo.
echo [1/4] Launching Backend FastAPI Server (:8000)...
call :LAUNCH_FASTAPI_ENV
echo.
echo [2/4] Launching Celery Worker (monitor,process,notify,forge)...
call :LAUNCH_CELERY_ENV
echo.
echo [3/4] Launching Celery Beat Scheduler...
call :LAUNCH_BEAT_ENV
echo.
echo [4/4] Launching Frontend Next.js App (:3000)...
call :LAUNCH_FRONTEND
goto DISPLAY_INFO

:START_CMD_API_FRONTEND_ENV
echo.
echo ========================================================
echo   [18] Local CMD Full Stack (API + Frontend, uses backend\.env)
echo ========================================================
echo.
echo [1/2] Launching Backend FastAPI Server (:8000)...
call :LAUNCH_FASTAPI_ENV
echo.
echo [2/2] Launching Frontend Next.js App (:3000)...
call :LAUNCH_FRONTEND
goto DISPLAY_INFO

:START_BACKEND_FULL
echo.
echo [1/3] Launching Backend FastAPI Server...
call :LAUNCH_FASTAPI
echo.
echo [2/3] Launching Celery Worker (monitor,process,notify,forge)...
call :LAUNCH_CELERY
echo.
echo [3/3] Launching Celery Beat Scheduler...
call :LAUNCH_BEAT
goto DISPLAY_INFO

:START_FASTAPI_ONLY
echo.
echo Launching Backend FastAPI Server...
call :LAUNCH_FASTAPI
goto DISPLAY_INFO

:START_CELERY_ONLY
echo.
echo [1/2] Launching Celery Worker (monitor,process,notify,forge)...
call :LAUNCH_CELERY
echo.
echo [2/2] Launching Celery Beat Scheduler...
call :LAUNCH_BEAT
goto DISPLAY_INFO

:START_FRONTEND
echo.
echo Launching Frontend Next.js App...
call :LAUNCH_FRONTEND
goto DISPLAY_INFO

:START_DOCKER_QUICK
echo.
echo [Docker] Quick start (compose up -d, no rebuild)...
call :CHECK_DOCKER
if errorlevel 1 goto END_FAIL
cd /d "%PROJECT_DIR%"
if not exist "docker-compose.yml" (
    echo [ERROR] docker-compose.yml not found in %PROJECT_DIR%
    goto END_FAIL
)
docker compose up -d
if errorlevel 1 (
    echo [ERROR] docker compose up failed.
    goto END_FAIL
)
call :DOCKER_STATUS
goto DISPLAY_DOCKER_INFO

:START_DOCKER_FULL
echo.
echo ========================================================
echo   [7] Full Docker stack - build + start all containers
echo ========================================================
echo.
call :CHECK_DOCKER
if errorlevel 1 goto END_FAIL

cd /d "%PROJECT_DIR%"
if not exist "docker-compose.yml" (
    echo [ERROR] docker-compose.yml not found in %PROJECT_DIR%
    goto END_FAIL
)

call :ENSURE_ENV_FILES

echo [1/5] Stopping any previous AutoJobs containers...
docker compose down --remove-orphans >nul 2>&1

echo [2/5] Building images (backend [api/workers/beat] and frontend)...
echo       This can take several minutes on first run.
docker compose build
if errorlevel 1 (
    echo [ERROR] docker compose build failed.
    goto END_FAIL
)

echo [3/5] Starting all services in detached mode...
docker compose up -d --remove-orphans
if errorlevel 1 (
    echo [ERROR] docker compose up failed.
    goto END_FAIL
)

echo [4/5] Waiting for API health (up to ~3 minutes)...
call :WAIT_API_HEALTH
if errorlevel 1 (
    echo [WARNING] API health check timed out. Showing container status anyway.
)

echo [5/5] Seeding admin user, default settings, resume, and NVIDIA/Google...
docker compose exec -T api python -m app.cli seed-admin
if errorlevel 1 (
    echo [WARNING] seed-admin failed. Check ADMIN_PASSWORD - min 8 chars - in backend\.env.
)

call :DOCKER_STATUS
goto DISPLAY_DOCKER_INFO

:START_DOCKER_UPDATE
echo.
echo ========================================================
echo   [8] Update Docker stack from option [7]
echo ========================================================
echo.
echo   Rebuilds images with latest code, recreates containers,
echo   and keeps DB/Redis volumes (no full wipe).
echo.
echo   Steps:
echo     1) docker compose build
echo     2) docker compose up -d --force-recreate --remove-orphans
echo.
call :CHECK_DOCKER
if errorlevel 1 goto END_FAIL

cd /d "%PROJECT_DIR%"
if not exist "docker-compose.yml" (
    echo [ERROR] docker-compose.yml not found in %PROJECT_DIR%
    goto END_FAIL
)

call :ENSURE_ENV_FILES

echo [1/3] Building updated images (uses cache when possible)...
docker compose build
if errorlevel 1 (
    echo [ERROR] docker compose build failed.
    goto END_FAIL
)

echo [2/3] Recreating containers with new images...
docker compose up -d --force-recreate --remove-orphans
if errorlevel 1 (
    echo [ERROR] docker compose up failed.
    goto END_FAIL
)

echo [3/3] Waiting for API health (up to ~3 minutes)...
call :WAIT_API_HEALTH
if errorlevel 1 (
    echo [WARNING] API health check timed out. Showing container status anyway.
)

call :DOCKER_STATUS
goto DISPLAY_DOCKER_INFO

:START_HYBRID
echo.
echo ========================================================
echo   [9] Hybrid mode - Docker DB/Redis + local CMD apps
echo ========================================================
echo.
echo   Docker:   db (autojobs_db), redis (autojobs_redis)
echo   CMD:      FastAPI (:8000), Celery Worker, Beat, Next.js (:3000)
echo.
call :CHECK_DOCKER
if errorlevel 1 goto END_FAIL

cd /d "%PROJECT_DIR%"
if not exist "docker-compose.yml" (
    echo [ERROR] docker-compose.yml not found in %PROJECT_DIR%
    goto END_FAIL
)

call :ENSURE_ENV_FILES

echo [1/6] Stopping Docker app containers so host ports stay free...
docker compose stop api worker-monitor worker-process worker-forge beat frontend nginx >nul 2>&1

echo [2/6] Starting Postgres + Redis in Docker...
docker compose up -d db redis
if errorlevel 1 (
    echo [ERROR] Failed to start db/redis containers.
    goto END_FAIL
)

echo [3/6] Waiting for db + redis health...
call :WAIT_DB_REDIS_HEALTH
if errorlevel 1 (
    echo [WARNING] db/redis health check timed out; continuing anyway.
)

echo [4/6] Running Alembic migrations and seeding admin/companies...
call :RUN_LOCAL_MIGRATE_AND_SEED

echo [5/6] Launching local backend API + Celery worker + Beat + frontend...
call :LAUNCH_FASTAPI
call :LAUNCH_CELERY
call :LAUNCH_BEAT
call :LAUNCH_FRONTEND

echo [6/6] Hybrid services requested.
call :DOCKER_STATUS
goto DISPLAY_HYBRID_INFO

:START_DOCKER_CLEAN
echo.
echo ========================================================
echo   [10] Docker clean rebuild (no-cache)
echo ========================================================
echo.
echo   Steps:
echo     1) docker compose down
echo     2) docker compose build --no-cache
echo     3) docker compose up -d
echo.
call :CHECK_DOCKER
if errorlevel 1 goto END_FAIL

cd /d "%PROJECT_DIR%"
if not exist "docker-compose.yml" (
    echo [ERROR] docker-compose.yml not found in %PROJECT_DIR%
    goto END_FAIL
)

call :ENSURE_ENV_FILES

echo [1/4] docker compose down...
docker compose down
if errorlevel 1 (
    echo [ERROR] docker compose down failed.
    goto END_FAIL
)

echo [2/4] docker compose build --no-cache...
echo       This rebuilds all images from scratch and can take a long time.
docker compose build --no-cache
if errorlevel 1 (
    echo [ERROR] docker compose build --no-cache failed.
    goto END_FAIL
)

echo [3/4] docker compose up -d...
docker compose up -d
if errorlevel 1 (
    echo [ERROR] docker compose up -d failed.
    goto END_FAIL
)

echo [4/4] Waiting for API health (up to ~3 minutes)...
call :WAIT_API_HEALTH
if errorlevel 1 (
    echo [WARNING] API health check timed out. Showing container status anyway.
)

call :DOCKER_STATUS
goto DISPLAY_DOCKER_INFO

:START_API_AND_FRONTEND
echo.
echo ========================================================
echo   [11] Backend API + Frontend (no Celery)
echo ========================================================
echo.
echo   Backend:  python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
echo   Frontend: npm.cmd run dev
echo.
call :ENSURE_ENV_FILES
echo [1/2] Launching Backend FastAPI Server (:8000)...
call :LAUNCH_FASTAPI_ENV
set "BACKEND_DIR=%PROJECT_DIR%backend"
if exist "%BACKEND_DIR%\.venv\Scripts\python.exe" (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
) else if exist "%BACKEND_DIR%\venv\Scripts\python.exe" (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
) else (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
)
exit /b 0

:LAUNCH_CELERY_ENV
set "BACKEND_DIR=%PROJECT_DIR%backend"
if exist "%BACKEND_DIR%\.venv\Scripts\python.exe" (
    start "AutoJobs - Celery Worker (monitor,process,notify,forge,outreach)" cmd /k "cd /d "%BACKEND_DIR%" && .venv\Scripts\python.exe -m celery -A app.workers.celery_app worker --loglevel=info -P solo -Q monitor,process,notify,forge,outreach"
) else if exist "%BACKEND_DIR%\venv\Scripts\python.exe" (
    start "AutoJobs - Celery Worker (monitor,process,notify,forge,outreach)" cmd /k "cd /d "%BACKEND_DIR%" && venv\Scripts\python.exe -m celery -A app.workers.celery_app worker --loglevel=info -P solo -Q monitor,process,notify,forge,outreach"
) else (
    start "AutoJobs - Celery Worker (monitor,process,notify,forge,outreach)" cmd /k "cd /d "%BACKEND_DIR%" && python -m celery -A app.workers.celery_app worker --loglevel=info -P solo -Q monitor,process,notify,forge,outreach"
)
exit /b 0

:LAUNCH_BEAT_ENV
set "BACKEND_DIR=%PROJECT_DIR%backend"
if exist "%BACKEND_DIR%\.venv\Scripts\python.exe" (
    start "AutoJobs - Celery Beat Scheduler" cmd /k "cd /d "%BACKEND_DIR%" && .venv\Scripts\python.exe -m celery -A app.workers.celery_app beat --loglevel=info"
) else if exist "%BACKEND_DIR%\venv\Scripts\python.exe" (
    start "AutoJobs - Celery Beat Scheduler" cmd /k "cd /d "%BACKEND_DIR%" && venv\Scripts\python.exe -m celery -A app.workers.celery_app beat --loglevel=info"
) else (
    start "AutoJobs - Celery Beat Scheduler" cmd /k "cd /d "%BACKEND_DIR%" && python -m celery -A app.workers.celery_app beat --loglevel=info"
)
exit /b 0

:LAUNCH_FASTAPI_PUBLIC
echo.
echo [2/2] Launching Frontend Next.js App (:3000)...
call :LAUNCH_FRONTEND
goto DISPLAY_INFO

:RUN_SEED_ONLY
echo.
echo ========================================================
echo   [12] Seed Admin, Settings, Resume and NVIDIA/Google
echo ========================================================
echo.
docker inspect -f "{{.State.Running}}" autojobs_api 2>nul | findstr /I "true" >nul
if not errorlevel 1 (
    echo [Docker] Running seed-admin inside autojobs_api container...
    docker compose exec -T api python -m app.cli seed-admin
) else (
    echo [Local] Running Alembic upgrade and seed-admin via local Python...
    call :RUN_LOCAL_MIGRATE_AND_SEED
)
echo.
pause
exit /b 0

:REDEPLOY_DOCKER_FRONTEND
echo.
echo ========================================================
echo   [13] Docker redeploy Frontend only
echo ========================================================
echo.
echo   Rebuilds only the frontend image and recreates only
echo   autojobs_frontend without touching db, redis, api, or workers.
echo.
echo   Steps:
echo     1) docker compose build frontend
echo     2) docker compose up -d --no-deps --force-recreate frontend
echo.
call :CHECK_DOCKER
if errorlevel 1 goto END_FAIL

cd /d "%PROJECT_DIR%"
if not exist "docker-compose.yml" (
    echo [ERROR] docker-compose.yml not found in %PROJECT_DIR%
    goto END_FAIL
)

call :ENSURE_ENV_FILES

echo [1/3] Building frontend image...
docker compose build frontend
if errorlevel 1 (
    echo [ERROR] docker compose build frontend failed.
    goto END_FAIL
)

echo [2/3] Recreating frontend container only...
docker compose up -d --no-deps --force-recreate frontend
if errorlevel 1 (
    echo [ERROR] docker compose up frontend failed.
    goto END_FAIL
)

echo [3/3] Waiting for frontend at http://localhost:3000...
call :WAIT_FRONTEND_HEALTH
if errorlevel 1 (
    echo [WARNING] Frontend readiness check timed out. Showing container status anyway.
)

call :DOCKER_STATUS
echo ========================================================
echo   Frontend redeployed in Docker
echo ========================================================
echo   - Dashboard:      http://localhost:3000
echo   - Frontend logs:  docker compose logs -f frontend
echo ========================================================
echo.
pause
exit /b 0

:START_RESUMEFORGE_ALL
echo.
echo ========================================================
echo   [14] ResumeForge Full Stack (docs\ResumeForge-main)
echo ========================================================
echo.
call :ENSURE_RESUMEFORGE_ENV
if errorlevel 1 goto END_FAIL
echo [1/2] Launching ResumeForge Go API Server (:8080)...
call :LAUNCH_RESUMEFORGE_BACKEND
if errorlevel 1 goto END_FAIL
echo.
echo [2/2] Launching ResumeForge Next.js Frontend (:3001)...
call :LAUNCH_RESUMEFORGE_FRONTEND
if errorlevel 1 goto END_FAIL
goto DISPLAY_RESUMEFORGE_INFO

:START_RESUMEFORGE_BACKEND
echo.
echo ========================================================
echo   [15] ResumeForge Backend Only (docs\ResumeForge-main)
echo ========================================================
echo.
call :ENSURE_RESUMEFORGE_ENV
if errorlevel 1 goto END_FAIL
echo Launching ResumeForge Go API Server (:8080)...
call :LAUNCH_RESUMEFORGE_BACKEND
if errorlevel 1 goto END_FAIL
goto DISPLAY_RESUMEFORGE_INFO

:START_RESUMEFORGE_FRONTEND
echo.
echo ========================================================
echo   [16] ResumeForge Frontend Only (docs\ResumeForge-main)
echo ========================================================
echo.
call :ENSURE_RESUMEFORGE_ENV
if errorlevel 1 goto END_FAIL
echo Launching ResumeForge Next.js Frontend (:3001)...
call :LAUNCH_RESUMEFORGE_FRONTEND
if errorlevel 1 goto END_FAIL
goto DISPLAY_RESUMEFORGE_INFO

:ENSURE_ENV_FILES
if not exist "%PROJECT_DIR%backend\.env" (
    if exist "%PROJECT_DIR%backend\.env.example" (
        echo [INFO] Creating backend\.env from backend\.env.example...
        copy "%PROJECT_DIR%backend\.env.example" "%PROJECT_DIR%backend\.env" >nul
        echo [OK] Created backend\.env - edit ADMIN_PASSWORD, SECRET_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
    ) else (
        echo [WARNING] backend\.env missing and no .env.example found.
    )
)
if not exist "%PROJECT_DIR%frontend\.env.local" (
    if exist "%PROJECT_DIR%frontend\.env.example" (
        echo [INFO] Creating frontend\.env.local from frontend\.env.example...
        copy "%PROJECT_DIR%frontend\.env.example" "%PROJECT_DIR%frontend\.env.local" >nul
        echo [OK] Created frontend\.env.local
    )
)
exit /b 0

:CHECK_DOCKER
where docker >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker is not installed or not on PATH.
    echo         Install Docker Desktop, then re-run.
    exit /b 1
)
docker info >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker daemon is not running.
    echo         Start Docker Desktop, wait until it is ready, then re-run.
    exit /b 1
)
docker compose version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] "docker compose" is unavailable.
    echo         Update Docker Desktop to a version with Compose V2.
    exit /b 1
)
echo [OK] Docker is available.
exit /b 0

:WAIT_API_HEALTH
set /a _tries=0
:WAIT_API_LOOP
set /a _tries+=1
curl -fsS "http://127.0.0.1:8000/api/v1/health" >nul 2>&1
if not errorlevel 1 (
    echo [OK] API is healthy via http://127.0.0.1:8000/api/v1/health
    exit /b 0
)
if !_tries! GEQ 36 (
    exit /b 1
)
timeout /t 5 /nobreak >nul
goto WAIT_API_LOOP

:WAIT_FRONTEND_HEALTH
set /a _tries=0
:WAIT_FRONTEND_LOOP
set /a _tries+=1
curl -fsS "http://127.0.0.1:3000" >nul 2>&1
if not errorlevel 1 (
    echo [OK] Frontend is responding via http://localhost:3000
    exit /b 0
)
if !_tries! GEQ 30 (
    exit /b 1
)
timeout /t 2 /nobreak >nul
goto WAIT_FRONTEND_LOOP

:WAIT_DB_REDIS_HEALTH
set /a _tries=0
:WAIT_DB_REDIS_LOOP
set /a _tries+=1
for /f "delims=" %%A in ('docker inspect -f "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}" autojobs_db 2^>nul') do set "_db_health=%%A"
for /f "delims=" %%A in ('docker inspect -f "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}" autojobs_redis 2^>nul') do set "_redis_health=%%A"
if /I "!_db_health!"=="healthy" if /I "!_redis_health!"=="healthy" (
    echo [OK] autojobs_db and autojobs_redis are healthy
    exit /b 0
)
if !_tries! GEQ 30 (
    echo [WARN] db=!_db_health! redis=!_redis_health!
    exit /b 1
)
timeout /t 2 /nobreak >nul
goto WAIT_DB_REDIS_LOOP

:RUN_LOCAL_MIGRATE_AND_SEED
set "BACKEND_DIR=%PROJECT_DIR%backend"
pushd "%BACKEND_DIR%"
if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe -m alembic upgrade head
    .venv\Scripts\python.exe -m app.cli seed-admin
) else if exist "venv\Scripts\python.exe" (
    venv\Scripts\python.exe -m alembic upgrade head
    venv\Scripts\python.exe -m app.cli seed-admin
) else (
    python -m alembic upgrade head
    python -m app.cli seed-admin
)
popd
exit /b 0

:DOCKER_STATUS
echo.
echo Container status:
docker compose ps
echo.
exit /b 0

:LAUNCH_FASTAPI
set "BACKEND_DIR=%PROJECT_DIR%backend"
if not defined REDIS_HOST_PORT set "REDIS_HOST_PORT=16379"
set "REDIS_URL=redis://localhost:%REDIS_HOST_PORT%/0"
set "CELERY_BROKER_URL=redis://localhost:%REDIS_HOST_PORT%/1"
set "CELERY_RESULT_BACKEND=redis://localhost:%REDIS_HOST_PORT%/2"
if exist "%BACKEND_DIR%\.venv\Scripts\activate.bat" (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && call .venv\Scripts\activate.bat && set REDIS_HOST_PORT=%REDIS_HOST_PORT% && set REDIS_URL=%REDIS_URL% && set CELERY_BROKER_URL=%CELERY_BROKER_URL% && set CELERY_RESULT_BACKEND=%CELERY_RESULT_BACKEND% && python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
) else if exist "%BACKEND_DIR%\venv\Scripts\activate.bat" (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && call venv\Scripts\activate.bat && set REDIS_HOST_PORT=%REDIS_HOST_PORT% && set REDIS_URL=%REDIS_URL% && set CELERY_BROKER_URL=%CELERY_BROKER_URL% && set CELERY_RESULT_BACKEND=%CELERY_RESULT_BACKEND% && python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
) else (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && set REDIS_HOST_PORT=%REDIS_HOST_PORT% && set REDIS_URL=%REDIS_URL% && set CELERY_BROKER_URL=%CELERY_BROKER_URL% && set CELERY_RESULT_BACKEND=%CELERY_RESULT_BACKEND% && python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
)
exit /b 0

:LAUNCH_FASTAPI_ENV
set "BACKEND_DIR=%PROJECT_DIR%backend"
if exist "%BACKEND_DIR%\.venv\Scripts\python.exe" (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
) else if exist "%BACKEND_DIR%\venv\Scripts\python.exe" (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
) else (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
)
exit /b 0

:LAUNCH_CELERY_ENV
set "BACKEND_DIR=%PROJECT_DIR%backend"
if exist "%BACKEND_DIR%\.venv\Scripts\python.exe" (
    start "AutoJobs - Celery Worker (monitor,process,notify,forge,outreach)" cmd /k "cd /d "%BACKEND_DIR%" && .venv\Scripts\python.exe -m celery -A app.workers.celery_app worker --loglevel=info -P solo -Q monitor,process,notify,forge,outreach"
) else if exist "%BACKEND_DIR%\venv\Scripts\python.exe" (
    start "AutoJobs - Celery Worker (monitor,process,notify,forge,outreach)" cmd /k "cd /d "%BACKEND_DIR%" && venv\Scripts\python.exe -m celery -A app.workers.celery_app worker --loglevel=info -P solo -Q monitor,process,notify,forge,outreach"
) else (
    start "AutoJobs - Celery Worker (monitor,process,notify,forge,outreach)" cmd /k "cd /d "%BACKEND_DIR%" && python -m celery -A app.workers.celery_app worker --loglevel=info -P solo -Q monitor,process,notify,forge,outreach"
)
exit /b 0

:LAUNCH_BEAT_ENV
set "BACKEND_DIR=%PROJECT_DIR%backend"
if exist "%BACKEND_DIR%\.venv\Scripts\python.exe" (
    start "AutoJobs - Celery Beat Scheduler" cmd /k "cd /d "%BACKEND_DIR%" && .venv\Scripts\python.exe -m celery -A app.workers.celery_app beat --loglevel=info"
) else if exist "%BACKEND_DIR%\venv\Scripts\python.exe" (
    start "AutoJobs - Celery Beat Scheduler" cmd /k "cd /d "%BACKEND_DIR%" && venv\Scripts\python.exe -m celery -A app.workers.celery_app beat --loglevel=info"
) else (
    start "AutoJobs - Celery Beat Scheduler" cmd /k "cd /d "%BACKEND_DIR%" && python -m celery -A app.workers.celery_app beat --loglevel=info"
)
exit /b 0

:LAUNCH_FASTAPI_PUBLIC
:: Option [11]: bind 0.0.0.0 so LAN/devices can reach the API; prefers .venv\python.exe
set "BACKEND_DIR=%PROJECT_DIR%backend"
if exist "%BACKEND_DIR%\.venv\Scripts\python.exe" (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && .venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
) else if exist "%BACKEND_DIR%\venv\Scripts\python.exe" (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
) else (
    start "AutoJobs - Backend API (:8000)" cmd /k "cd /d "%BACKEND_DIR%" && python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
)
exit /b 0

:LAUNCH_CELERY
set "BACKEND_DIR=%PROJECT_DIR%backend"
if not defined REDIS_HOST_PORT set "REDIS_HOST_PORT=16379"
set "REDIS_URL=redis://localhost:%REDIS_HOST_PORT%/0"
set "CELERY_BROKER_URL=redis://localhost:%REDIS_HOST_PORT%/1"
set "CELERY_RESULT_BACKEND=redis://localhost:%REDIS_HOST_PORT%/2"
if exist "%BACKEND_DIR%\.venv\Scripts\activate.bat" (
    start "AutoJobs - Celery Worker (monitor,process,notify,forge,outreach)" cmd /k "cd /d "%BACKEND_DIR%" && call .venv\Scripts\activate.bat && set REDIS_HOST_PORT=%REDIS_HOST_PORT% && set REDIS_URL=%REDIS_URL% && set CELERY_BROKER_URL=%CELERY_BROKER_URL% && set CELERY_RESULT_BACKEND=%CELERY_RESULT_BACKEND% && celery -A app.workers.celery_app worker --loglevel=info -P solo -Q monitor,process,notify,forge,outreach"
) else if exist "%BACKEND_DIR%\venv\Scripts\activate.bat" (
    start "AutoJobs - Celery Worker (monitor,process,notify,forge,outreach)" cmd /k "cd /d "%BACKEND_DIR%" && call venv\Scripts\activate.bat && set REDIS_HOST_PORT=%REDIS_HOST_PORT% && set REDIS_URL=%REDIS_URL% && set CELERY_BROKER_URL=%CELERY_BROKER_URL% && set CELERY_RESULT_BACKEND=%CELERY_RESULT_BACKEND% && celery -A app.workers.celery_app worker --loglevel=info -P solo -Q monitor,process,notify,forge,outreach"
) else (
    start "AutoJobs - Celery Worker (monitor,process,notify,forge,outreach)" cmd /k "cd /d "%BACKEND_DIR%" && set REDIS_HOST_PORT=%REDIS_HOST_PORT% && set REDIS_URL=%REDIS_URL% && set CELERY_BROKER_URL=%CELERY_BROKER_URL% && set CELERY_RESULT_BACKEND=%CELERY_RESULT_BACKEND% && celery -A app.workers.celery_app worker --loglevel=info -P solo -Q monitor,process,notify,forge,outreach"
)
exit /b 0

:LAUNCH_BEAT
set "BACKEND_DIR=%PROJECT_DIR%backend"
if not defined REDIS_HOST_PORT set "REDIS_HOST_PORT=16379"
set "REDIS_URL=redis://localhost:%REDIS_HOST_PORT%/0"
set "CELERY_BROKER_URL=redis://localhost:%REDIS_HOST_PORT%/1"
set "CELERY_RESULT_BACKEND=redis://localhost:%REDIS_HOST_PORT%/2"
if exist "%BACKEND_DIR%\.venv\Scripts\activate.bat" (
    start "AutoJobs - Celery Beat Scheduler" cmd /k "cd /d "%BACKEND_DIR%" && call .venv\Scripts\activate.bat && set REDIS_HOST_PORT=%REDIS_HOST_PORT% && set REDIS_URL=%REDIS_URL% && set CELERY_BROKER_URL=%CELERY_BROKER_URL% && set CELERY_RESULT_BACKEND=%CELERY_RESULT_BACKEND% && celery -A app.workers.celery_app beat --loglevel=info"
) else if exist "%BACKEND_DIR%\venv\Scripts\activate.bat" (
    start "AutoJobs - Celery Beat Scheduler" cmd /k "cd /d "%BACKEND_DIR%" && call venv\Scripts\activate.bat && set REDIS_HOST_PORT=%REDIS_HOST_PORT% && set REDIS_URL=%REDIS_URL% && set CELERY_BROKER_URL=%CELERY_BROKER_URL% && set CELERY_RESULT_BACKEND=%CELERY_RESULT_BACKEND% && celery -A app.workers.celery_app beat --loglevel=info"
) else (
    start "AutoJobs - Celery Beat Scheduler" cmd /k "cd /d "%BACKEND_DIR%" && set REDIS_HOST_PORT=%REDIS_HOST_PORT% && set REDIS_URL=%REDIS_URL% && set CELERY_BROKER_URL=%CELERY_BROKER_URL% && set CELERY_RESULT_BACKEND=%CELERY_RESULT_BACKEND% && celery -A app.workers.celery_app beat --loglevel=info"
)
exit /b 0

:LAUNCH_FRONTEND
set "FRONTEND_DIR=%PROJECT_DIR%frontend"
if not exist "%FRONTEND_DIR%\package.json" (
    echo [ERROR] Frontend package.json not found under frontend\
    exit /b 1
)
start "AutoJobs - Frontend (Next.js :3000)" cmd /k "cd /d "%FRONTEND_DIR%" && npm.cmd run dev"
exit /b 0

:ENSURE_RESUMEFORGE_ENV
set "RF_ROOT=%PROJECT_DIR%docs\ResumeForge-main"
set "RF_BACKEND_DIR=%RF_ROOT%\backend"
set "RF_FRONTEND_DIR=%RF_ROOT%\frontend"
if not defined RESUMEFORGE_API_ADDR set "RESUMEFORGE_API_ADDR=127.0.0.1:8080"
if not defined RESUMEFORGE_FRONTEND_PORT set "RESUMEFORGE_FRONTEND_PORT=3001"
if not exist "%RF_ROOT%" (
    echo [ERROR] ResumeForge directory not found at %RF_ROOT%
    exit /b 1
)
if not exist "%RF_BACKEND_DIR%\.env" (
    if exist "%RF_BACKEND_DIR%\.env.example" (
        echo [INFO] Creating docs\ResumeForge-main\backend\.env from .env.example...
        copy "%RF_BACKEND_DIR%\.env.example" "%RF_BACKEND_DIR%\.env" >nul
        echo [OK] Created docs\ResumeForge-main\backend\.env
    )
)
exit /b 0

:LAUNCH_RESUMEFORGE_BACKEND
where go >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Go is not installed or not on PATH. Install Go 1.24+ to run ResumeForge backend.
    exit /b 1
)
if not exist "%RF_BACKEND_DIR%\go.mod" (
    echo [ERROR] ResumeForge backend go.mod not found under %RF_BACKEND_DIR%
    exit /b 1
)
if exist "%RF_BACKEND_DIR%\.env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%RF_BACKEND_DIR%\.env") do (
        if not "%%~A"=="" set "%%~A=%%~B"
    )
)
set "RESUMEFORGE_CORS_ORIGIN=http://127.0.0.1:%RESUMEFORGE_FRONTEND_PORT%"
start "ResumeForge - Go API (%RESUMEFORGE_API_ADDR%)" cmd /k "cd /d "%RF_BACKEND_DIR%" && go run ./cmd/api"
exit /b 0

:LAUNCH_RESUMEFORGE_FRONTEND
if not exist "%RF_FRONTEND_DIR%\package.json" (
    echo [ERROR] ResumeForge frontend package.json not found under %RF_FRONTEND_DIR%
    exit /b 1
)
set "RESUMEFORGE_INTERNAL_API_URL=http://%RESUMEFORGE_API_ADDR%"
where pnpm.cmd >nul 2>&1
if not errorlevel 1 (
    if not exist "%RF_FRONTEND_DIR%\node_modules" (
        echo [INFO] Installing ResumeForge frontend dependencies via pnpm...
        start "ResumeForge - Frontend (Next.js :%RESUMEFORGE_FRONTEND_PORT%)" cmd /k "cd /d "%RF_FRONTEND_DIR%" && pnpm.cmd install && pnpm.cmd exec next dev -H 127.0.0.1 -p %RESUMEFORGE_FRONTEND_PORT%"
    ) else (
        start "ResumeForge - Frontend (Next.js :%RESUMEFORGE_FRONTEND_PORT%)" cmd /k "cd /d "%RF_FRONTEND_DIR%" && pnpm.cmd exec next dev -H 127.0.0.1 -p %RESUMEFORGE_FRONTEND_PORT%"
    )
) else (
    if not exist "%RF_FRONTEND_DIR%\node_modules" (
        echo [INFO] Installing ResumeForge frontend dependencies via npm...
        start "ResumeForge - Frontend (Next.js :%RESUMEFORGE_FRONTEND_PORT%)" cmd /k "cd /d "%RF_FRONTEND_DIR%" && npm.cmd install && npx.cmd next dev -H 127.0.0.1 -p %RESUMEFORGE_FRONTEND_PORT%"
    ) else (
        start "ResumeForge - Frontend (Next.js :%RESUMEFORGE_FRONTEND_PORT%)" cmd /k "cd /d "%RF_FRONTEND_DIR%" && npx.cmd next dev -H 127.0.0.1 -p %RESUMEFORGE_FRONTEND_PORT%"
    )
)
exit /b 0

:DISPLAY_RESUMEFORGE_INFO
echo.
echo ========================================================
echo   ResumeForge services are starting in dedicated CMD windows!
echo ========================================================
echo   - Go Backend API: http://%RESUMEFORGE_API_ADDR%
echo   - Health Check:   http://%RESUMEFORGE_API_ADDR%/api/health
echo   - Frontend App:   http://127.0.0.1:%RESUMEFORGE_FRONTEND_PORT%
echo.
echo   Notes:
echo   - Runs on :%RESUMEFORGE_FRONTEND_PORT% / %RESUMEFORGE_API_ADDR% so it can run alongside AutoJobs (:3000 / :8000).
echo   - Env file: docs\ResumeForge-main\backend\.env
echo ========================================================
echo   Press any key or close this window when done.
echo.
pause
exit /b 0

:DISPLAY_INFO
echo.
echo ========================================================
echo   Services are starting in dedicated CMD windows!
echo ========================================================
echo   - Backend API:    http://127.0.0.1:8000
echo   - Health Check:   http://127.0.0.1:8000/api/v1/health
echo   - Frontend App:   http://localhost:3000
echo ========================================================
echo   Press any key or close this window when done.
echo.
pause
exit /b 0

:DISPLAY_HYBRID_INFO
echo.
echo ========================================================
echo   Hybrid mode is up
echo ========================================================
echo   Docker:
echo   - Postgres:       localhost:5432 (autojobs_db)
echo   - Redis:          localhost:16379 (autojobs_redis)
echo.
echo   Local CMD windows:
echo   - Backend API:    http://127.0.0.1:8000
echo   - Health Check:   http://127.0.0.1:8000/api/v1/health
echo   - Frontend App:   http://localhost:3000
echo   - Celery Worker:  monitor,process,notify,forge (-P solo)
echo   - Celery Beat:    60s scheduler + 30s heartbeats
echo.
echo   Notes:
echo   - Docker api/worker-monitor/worker-process/worker-forge/beat/frontend/nginx were stopped.
echo   - Stop Docker data services later with: docker compose stop db redis
echo ========================================================
echo   Press any key or close this window when done.
echo.
pause
exit /b 0

:DISPLAY_DOCKER_INFO
echo.
echo ========================================================
echo   Docker full stack is up
echo ========================================================
echo   Services: db, redis, api, worker-monitor, worker-process, worker-forge, beat, frontend
echo.
echo   URLs:
echo   - Dashboard:      http://localhost:3000
echo   - Backend API:    http://127.0.0.1:8000
echo   - Health Check:   http://127.0.0.1:8000/api/v1/health
echo.
echo   Host ports (for local tools):
echo   - Postgres:       localhost:5432
echo   - Redis:          localhost:16379  (not 6379; Windows Hyper-V reserves 6379)
echo.
echo   Useful commands (from project root):
echo   - Status:         docker compose ps
echo   - Logs (all):     docker compose logs -f
echo   - Logs (api):     docker compose logs -f api
echo   - Seed admin:     docker compose exec api python -m app.cli seed-admin
echo   - Stop:           docker compose down
echo ========================================================
echo.
pause
exit /b 0

:END_FAIL
echo.
echo [FAILED] Fix the error above, then re-run start.bat.
echo.
pause
exit /b 1
