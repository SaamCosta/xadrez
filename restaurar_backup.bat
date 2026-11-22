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

if not exist ".venv\Scripts\python.exe" (
    echo [ERRO] O app não está instalado nesta pasta. Rode o instalar.bat antes.
    goto :fim
)

".venv\Scripts\python.exe" ferramentas\restaurar_backup.py %*

:fim
echo.
pause
