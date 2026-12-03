@echo off
setlocal
cd /d "%~dp0"

set "FONTE=%~1"
if "%FONTE%"=="" set "FONTE=0"
set "CALIB=%~2"
if "%CALIB%"=="" set "CALIB=celular-hotel"
set "DEPLOY_URL=%~3"

if not exist "saida\demo-api" mkdir "saida\demo-api"

if not exist ".venv-api\Scripts\python.exe" (
  py -3.11 -m venv .venv-api
  if errorlevel 1 goto falha_python
  .venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt
)

set "VIGIA_API_URL=http://127.0.0.1:8000"
set "VIGIA_CAMERA_ID=mesa-ao-vivo"

echo [1/4] Verificando API local na porta 8000...
curl.exe -fsS http://127.0.0.1:8000/api/v1/health >nul 2>&1
if errorlevel 1 (
  echo API nao encontrada. Iniciando...
  start "VIGIA API" cmd /k "cd /d "%~dp0" && ".venv-api\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
  timeout /t 3 /nobreak >nul
) else (
  echo API ja esta ativa. Reutilizando porta 8000.
)

echo [2/4] Construindo o site local...
cd web
call npm run build
if errorlevel 1 goto falha_web
curl.exe -fsS http://127.0.0.1:4173/ >nul 2>&1
if errorlevel 1 (
  echo Preview nao encontrado. Iniciando...
  start "VIGIA Web" cmd /k "cd /d "%~dp0\web" && npm run preview -- --host 127.0.0.1 --port 4173 --bypass-lock"
) else (
  echo Preview ja esta ativo. Reutilizando porta 4173.
)
cd /d "%~dp0"

if not "%DEPLOY_URL%"=="" (
  if "%VIGIA_INGEST_TOKEN%"=="" (
    echo [aviso] DEPLOY_URL informado, mas VIGIA_INGEST_TOKEN nao esta definido.
  ) else (
    echo [3/4] Iniciando ponte para a Vercel...
    set "VIGIA_INGEST_URL=%DEPLOY_URL%/api/ingest"
    set "VIGIA_CLIP_URL=%DEPLOY_URL%/api/clip"
    set "VIGIA_SNAPSHOT_URL=%DEPLOY_URL%/api/snapshot"
    start "VIGIA Ponte" cmd /k "cd /d "%~dp0" && python bridge\vigia_bridge.py --cam mesa-ao-vivo --w 640 --h 480 --hz 2 --snapshot-url "%VIGIA_SNAPSHOT_URL%" "
  )
) else (
  echo [3/4] Ponte em nuvem nao iniciada. Use o terceiro parametro para informar a URL da Vercel.
)

echo [4/4] Iniciando motor com a fonte: %FONTE%
set "BACKEND_CAMERA=dshow"
for /f "delims=" %%U in ("%FONTE%") do (
  echo %%U | findstr /R /I "^rtsp:// ^rtsps:// ^http:// ^https:// ^rtmp://" >nul
  if not errorlevel 1 set "BACKEND_CAMERA=auto"
)
python demo_integrada_v3.py --video "%FONTE%" --fonte camera --calib-nome "%CALIB%" --modelo yolo26n.pt --largura-carga 0.6 --resolucao 1280x720 --fps-alvo 30 --backend-camera %BACKEND_CAMERA% --saida saida/demo-api --dump --api-url http://127.0.0.1:8000 --camera-id mesa-ao-vivo

echo.
echo Fluxo encerrado.
pause
exit /b 0

:falha_python
echo Falha ao preparar o Python da API.
pause
exit /b 1

:falha_web
echo Falha ao construir o site.
cd /d "%~dp0"
pause
exit /b 1
