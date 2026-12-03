@echo off
cd /d "%~dp0"
set "VIGIA_API_URL=http://127.0.0.1:8000"
set "VIGIA_CAMERA_ID=mesa-ao-vivo"
if not exist "saida\demo-api" mkdir "saida\demo-api"

rem Uso opcional com camera ao vivo:
rem   iniciar-demo-api.bat 0
rem   iniciar-demo-api.bat rtsp://192.168.0.20:8554/live celular-hotel
rem Para ajustar resolucao/fps/backend, rode o python demo_integrada_v3.py com
rem --resolucao 1280x720 --fps-alvo 30 --backend-camera dshow.
if "%~1"=="" goto arquivo
set "CALIB=celular-hotel"
if not "%~2"=="" set "CALIB=%~2"
echo [camera] fonte=%~1 calibracao=%CALIB%
python demo_integrada_v3.py --video "%~1" --fonte camera --calib-nome "%CALIB%" --modelo yolo26n.pt --reusar-calib --largura-carga 0.6 --saida saida/demo-api --dump --api-url "http://127.0.0.1:8000" --camera-id mesa-ao-vivo
goto :eof

:arquivo
rem Usa a calibracao ATUAL (ArUco 0,30 m / carga 0,6 m). A antiga ine_calib.json distorce a profundidade 3D.
set "VIDEO=sintetico(1).mp4"
set "CALIB=sintetico(1)_calib.json"
if exist "%USERPROFILE%\Downloads\sintetico_2.mp4" (
    set "VIDEO=%USERPROFILE%\Downloads\sintetico_2.mp4"
    set "CALIB=sintetico_2_calib.json"
)
copy /Y "saida\%CALIB%" "saida\demo-api\%CALIB%" >nul
python demo_integrada_v3.py --video "%VIDEO%" --modelo yolo26n.pt --reusar-calib --largura-carga 0.6 --saida saida/demo-api --dump
