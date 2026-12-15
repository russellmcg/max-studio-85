@echo off
setlocal
cd /d "%~dp0"
title Max - Broadcast Studio 85
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%USERPROFILE%\.local\bin;%PATH%"
if exist ".venv\Scripts\python.exe" if exist ".venv\studio-voice-v2-ready" goto launch
where uv.exe >nul 2>&1
if errorlevel 1 (
  echo Max uses uv to install an isolated Python runtime. Windows Package Manager will install uv.
  winget install --id astral-sh.uv --exact --source winget --scope user
  if errorlevel 1 goto failed
)
where uv.exe >nul 2>&1
if errorlevel 1 goto failed
if not exist ".venv\Scripts\python.exe" (
  uv venv --python 3.13 .venv
  if errorlevel 1 goto failed
)
uv pip install --python ".venv\Scripts\python.exe" -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -B accelerate_voice.py
if errorlevel 1 goto failed
echo ready > ".venv\studio-voice-v2-ready"
:launch
".venv\Scripts\python.exe" -B start.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Setup stopped. Check the message above and see README.md for recovery steps.
pause
exit /b 1
