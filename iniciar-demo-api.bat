@echo off
cd /d "%~dp0"
set "VIGIA_API_URL=http://127.0.0.1:8000"
if not exist "saida\demo-api" mkdir "saida\demo-api"
copy /Y "saida\ine_calib.json" "saida\demo-api\ine_calib.json" >nul
python demo_integrada_v3.py --video ine.mp4 --modelo yolo26n.pt --reusar-calib --ja-icada --saida saida/demo-api --dump
