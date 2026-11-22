@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Instalação do Xadrez

echo ============================================
echo   Instalação do Xadrez
echo ============================================
echo.

rem Pacote dos amigos (7.2): a pasta já tem o Python embutido em python\ e não precisa de internet.
rem Sem ele, é a instalação de desenvolvimento: cria a .venv, instala as dependências e baixa o Stockfish.
if exist "python\python.exe" goto :pacote

rem 1. Python: usa o lançador "py" (3.13) se existir; senão o "python" do PATH
set "PYTHON="
py -3.13 --version >nul 2>&1 && set "PYTHON=py -3.13"
if not defined PYTHON (
    python --version >nul 2>&1 && set "PYTHON=python"
)
if not defined PYTHON (
    echo [ERRO] Python não encontrado. Instale o Python 3.13 e rode este arquivo de novo.
    goto :falha
)

rem 2. Ambiente Python local (.venv), dentro desta pasta
if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Criando o ambiente Python em .venv ...
    %PYTHON% -m venv .venv || goto :falha
) else (
    echo [1/4] Ambiente .venv já existe.
)

echo [2/4] Instalando as dependências ...
".venv\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check -q || goto :falha
".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check -q || goto :falha

echo [3/4] Preparando o Stockfish ...
".venv\Scripts\python.exe" ferramentas\baixar_stockfish.py || goto :falha

echo [4/4] Criando o atalho na área de trabalho ...
powershell -NoProfile -ExecutionPolicy Bypass -File ferramentas\criar_atalho.ps1 || goto :falha

echo.
echo Pronto! Abra o app pelo ícone "Xadrez" na área de trabalho.
echo.
if not "%1"=="/silencioso" pause
exit /b 0

:pacote
"python\python.exe" ferramentas\instalar_pacote.py %*
if errorlevel 1 goto :falha_pacote
echo.
if not "%1"=="/silencioso" pause
exit /b 0

:falha_pacote
echo.
echo Se não conseguir resolver, mande uma foto desta janela para quem te passou o app.
echo.
if not "%1"=="/silencioso" pause
exit /b 1

:falha
echo.
echo A instalação não terminou. Veja a mensagem acima.
echo.
if not "%1"=="/silencioso" pause
exit /b 1
