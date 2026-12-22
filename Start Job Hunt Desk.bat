@echo off
REM Double-click to open the Job Hunt Desk web app.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First-time setup: creating .venv and installing packages...
  python -m venv .venv || goto :error
  ".venv\Scripts\pip" install -r requirements.txt || goto :error
  if not exist ".env" copy ".env.example" ".env" >nul
)
".venv\Scripts\python" -m jobhunt ui
goto :eof
:error
echo Setup failed. Is Python 3.11+ installed and on PATH?
pause
