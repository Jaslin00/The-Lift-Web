@echo off
setlocal
set "FAIRTAXI_BACKEND=sqlite"
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
.venv\Scripts\python.exe storage.py --startup || exit /b 1
.venv\Scripts\python.exe setup_accounts.py || exit /b 1
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
