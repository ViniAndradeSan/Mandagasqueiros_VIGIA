@echo off
cd /d "%~dp0"
set "VIGIA_API_URL=http://127.0.0.1:8000"
if not exist "saida\demo-api" mkdir "saida\demo-api"
rem Usa a calibracao ATUAL (ArUco 0,30 m / carga 0,6 m). A antiga ine_calib.json distorce a profundidade 3D.
set "VIDEO=sintetico(1).mp4"
set "CALIB=sintetico(1)_calib.json"
if exist "%USERPROFILE%\Downloads\sintetico_2.mp4" (
    set "VIDEO=%USERPROFILE%\Downloads\sintetico_2.mp4"
    set "CALIB=sintetico_2_calib.json"
)
copy /Y "saida\%CALIB%" "saida\demo-api\%CALIB%" >nul
python demo_integrada_v3.py --video "%VIDEO%" --modelo yolo26n.pt --reusar-calib --largura-carga 0.6 --saida saida/demo-api --dump
