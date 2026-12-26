@echo off
setlocal
chcp 65001 >nul
title SmartFactory 3D
cd /d "%~dp0"

set "PYCMD="
py -3 -c "import sys" >nul 2>nul && set "PYCMD=py -3"
if not defined PYCMD python -c "import sys" >nul 2>nul && set "PYCMD=python"

if not defined PYCMD (
  echo [SmartFactory] Python 3.10+ not found.
  echo [SmartFactory] Install it from https://www.python.org/downloads/
  echo [SmartFactory] and tick "Add python.exe to PATH", then run this file again.
  start "" "https://www.python.org/downloads/"
  pause
  exit /b 1
)

%PYCMD% run.py %*
if errorlevel 1 pause
endlocal
