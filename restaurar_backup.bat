@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Restaurar um backup do Xadrez

echo ============================================
echo   Restaurar um backup do Xadrez
echo ============================================
echo.
echo Feche o app de Xadrez antes de continuar.
echo.

rem O Python embutido do pacote (python\) ou o da .venv de desenvolvimento
set "PYTHON=python\python.exe"
if not exist "%PYTHON%" set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo [ERRO] O app não está instalado nesta pasta. Rode o instalar.bat antes.
    goto :fim
)

"%PYTHON%" ferramentas\restaurar_backup.py %*

:fim
echo.
pause
