@echo off
cd /d "%~dp0"
if not exist ".venv-api\Scripts\python.exe" (
  py -3.11 -m venv .venv-api || exit /b 1
  .venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt || exit /b 1
)
.venv-api\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
