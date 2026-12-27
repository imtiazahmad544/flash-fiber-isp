@echo off
title Flash Fiber ISP Management System
cd /d "%~dp0"
echo ============================================================
echo   Flash Fiber ISP Management System
echo ============================================================
echo.

REM --- Find Python (py launcher first, then python on PATH) ---
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo [ERROR] Python was not found on this computer.
  echo Install Python 3.10 or newer from https://www.python.org/downloads/
  echo IMPORTANT: tick "Add python.exe to PATH" during installation,
  echo then double-click this file again.
  pause
  exit /b 1
)

REM --- One-time setup: virtual environment (stdlib only, nothing to download) ---
if not exist ".venv\Scripts\python.exe" (
  echo First run: creating local environment ^(one time only^)...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo [WARN] Could not create venv - continuing with system Python.
    set "RUNPY=%PY%"
  ) else (
    set "RUNPY=.venv\Scripts\python.exe"
  )
) else (
  set "RUNPY=.venv\Scripts\python.exe"
)

REM --- One-time desktop shortcut ---
if not exist "%USERPROFILE%\Desktop\Flash Fiber ISP.lnk" (
  powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Flash Fiber ISP.lnk'); $s.TargetPath='%~f0'; $s.WorkingDirectory='%~dp0'; $s.Save()" >nul 2>nul
  echo Desktop shortcut "Flash Fiber ISP" created.
)

echo Starting server... your browser will open at http://127.0.0.1:8017
echo See START-HERE.txt for starting accounts. Change every
echo starting password before real use.
echo Keep this window open while using the system. Close it to stop.
echo.
start "" /min cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8017"
%RUNPY% app.py
echo.
echo Server stopped.
pause
