@echo off
chcp 65001 >nul
title Valle Grande
cd /d "%~dp0"
set PYTHONUTF8=1
py -3 --version >nul 2>&1
if not errorlevel 1 (
  py -3 iniciar.py %*
  goto fin
)
python --version >nul 2>&1
if not errorlevel 1 (
  python iniciar.py %*
  goto fin
)
echo Falta Python. Se abrira la pagina de descarga.
echo Instalalo marcando "Add python.exe to PATH" y vuelve a abrir este archivo.
start https://www.python.org/downloads/
:fin
pause
