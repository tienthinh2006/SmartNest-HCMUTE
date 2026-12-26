@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto install
where py >nul 2>&1
if errorlevel 1 (
 python -m venv .venv
) else (
 py -3 -m venv .venv
)
:install
if not exist .env copy /y .env.example .env >nul
if not exist .venv\Scripts\python.exe goto fail
.venv\Scripts\python.exe -c "import PyQt5.QtWidgets, pyqtgraph, sklearn, requests, dotenv" >nul 2>&1
if errorlevel 1 (
 .venv\Scripts\python.exe -m pip install -r requirements.txt
 if errorlevel 1 goto fail
)
.venv\Scripts\python.exe main.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Check Python 3.11 or 3.12 and Internet connection.
pause
