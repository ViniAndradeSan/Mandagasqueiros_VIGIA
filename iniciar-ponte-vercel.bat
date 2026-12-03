@echo off
setlocal
cd /d "%~dp0"

if "%~1"=="" (
  echo Uso: iniciar-ponte-vercel.bat https://SEU-SITE.vercel.app
  pause
  exit /b 1
)

if "%VIGIA_INGEST_TOKEN%"=="" (
  echo Defina VIGIA_INGEST_TOKEN no ambiente antes de executar a ponte.
  pause
  exit /b 1
)

set "DEPLOY_URL=%~1"
for /f "tokens=1 delims=#" %%U in ("%DEPLOY_URL%") do set "DEPLOY_URL=%%~U"
if "%DEPLOY_URL:~-1%"=="/" set "DEPLOY_URL=%DEPLOY_URL:~0,-1%"
set "VIGIA_INGEST_URL=%DEPLOY_URL%/api/ingest"
set "VIGIA_CLIP_URL=%DEPLOY_URL%/api/clip"
set "VIGIA_SNAPSHOT_URL=%DEPLOY_URL%/api/snapshot"

python bridge\vigia_bridge.py --cam mesa-ao-vivo --w 640 --h 480 --hz 2 --snapshot-url "%VIGIA_SNAPSHOT_URL%"
pause
