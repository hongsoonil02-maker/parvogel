@echo off
chcp 65001 >nul
cd /d "%~dp0\..\.."

set "LOG_FILE=%~dp0..\output\factory_daily.log"

echo ======================================================= >> "%LOG_FILE%" 2>&1
echo [PARVOGEL LOCAL WORKER - 1A MODE: GITHUB ACTIONS OWNS SHORTS] >> "%LOG_FILE%" 2>&1
echo Current Time: %DATE% %TIME% >> "%LOG_FILE%" 2>&1
echo ======================================================= >> "%LOG_FILE%" 2>&1

set "PYTHON_EXE=C:\Users\master\AppData\Local\Python\bin\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"

REM [1/3] Local external shorts folder ingestion watcher
echo [1/3] Scanning external shorts drop folder... >> "%LOG_FILE%" 2>&1
"%PYTHON_EXE%" marketing_factory\core\external_shorts_watcher.py >> "%LOG_FILE%" 2>&1
if errorlevel 1 set "WATCHER_EXIT=%ERRORLEVEL%"
if errorlevel 1 echo [WARN] external_shorts_watcher.py failed (exit %ERRORLEVEL%) >> "%LOG_FILE%" 2>&1

REM [2/3] Local Playwright Naver Blog Hybrid Queue worker (disabled by default: Bird owns Naver Blog draft/publish)
set "NAVER_EXIT=0"
if /i "%ENABLE_LOCAL_NAVER_WORKER%"=="1" (
  echo [2/3] Running local Naver Blog hybrid queue worker... >> "%LOG_FILE%" 2>&1
  "%PYTHON_EXE%" marketing_factory\run_local_naver_worker.py >> "%LOG_FILE%" 2>&1
  set "NAVER_EXIT=%ERRORLEVEL%"
  if not "%NAVER_EXIT%"=="0" echo [FAIL] run_local_naver_worker.py exited with %NAVER_EXIT% >> "%LOG_FILE%" 2>&1
) else (
  echo [2/3] SKIPPED local Naver worker (ENABLE_LOCAL_NAVER_WORKER!=1; Bird handles Naver Blog draft/publish) >> "%LOG_FILE%" 2>&1
)

REM NOTE (1A Architecture): YouTube Shorts / Instagram Reels / TikTok / Facebook / Bluesky
REM are dispatched exclusively by GitHub Actions (.github/workflows/marketing-factory.yml)
REM at 07:00 KST daily to guarantee zero duplicate uploads.

REM [3/3] Refresh local analytics funnel dashboard
echo [3/3] Updating Funnel Dashboard... >> "%LOG_FILE%" 2>&1
"%PYTHON_EXE%" marketing_factory\core\dashboard_service.py >> "%LOG_FILE%" 2>&1
if errorlevel 1 set "DASH_EXIT=%ERRORLEVEL%"
if errorlevel 1 echo [WARN] dashboard_service.py failed (exit %ERRORLEVEL%) >> "%LOG_FILE%" 2>&1

REM [EXIT] Propagate failures instead of always returning 0 (False Green 방지)
REM - 네이버 워커 종료 코드 우선: 0 정상, 1 발행 실패, 2 네이버 세션 문제
set "EXIT_CODE=%NAVER_EXIT%"
if not "%EXIT_CODE%"=="0" goto finalize
if defined WATCHER_EXIT set "EXIT_CODE=1"
if not "%EXIT_CODE%"=="0" goto finalize
if defined DASH_EXIT set "EXIT_CODE=1"

:finalize
echo ======================================================= >> "%LOG_FILE%" 2>&1
echo [LOCAL WORKER COMPLETE] Exit Code: %EXIT_CODE% >> "%LOG_FILE%" 2>&1
echo ======================================================= >> "%LOG_FILE%" 2>&1
exit /b %EXIT_CODE%
