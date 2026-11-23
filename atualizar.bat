@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Atualizar o Xadrez

echo ============================================
echo   Atualizar o Xadrez (sem perder os seus dados)
echo ============================================
echo.

rem Rode este arquivo da pasta da VERSÃO NOVA (o .zip novo extraído em qualquer lugar).
rem Ele acha a pasta instalada pelo atalho da área de trabalho, guarda um backup, troca os arquivos do app
rem e mantém a pasta dados (partidas, progresso e configurações). Ver ferramentas\atualizar_pacote.py.
if not exist "python\python.exe" (
    echo [ERRO] Esta pasta não é a de um pacote do Xadrez: falta a pasta python.
    echo Para quem desenvolve o app: a versão nova vem pelo git.
    set "CODIGO=1"
    goto :fim
)

"python\python.exe" ferramentas\atualizar_pacote.py %*
set "CODIGO=%errorlevel%"
if not "%CODIGO%"=="0" (
    echo.
    echo Se não conseguir resolver, mande uma foto desta janela para quem te passou o app.
)

:fim
echo.
if not "%1"=="/silencioso" pause
exit /b %CODIGO%
