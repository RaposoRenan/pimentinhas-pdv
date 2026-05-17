@echo off
title Pimentinhas Lanches - Sistema
color 4F
echo.
echo  ===================================================
echo      Pimentinhas Lanches - Sistema de Caixa
echo  ===================================================
echo.

cd /d "%~dp0"

python --version >nul 2>&1
if errorlevel 1 (
    echo  ERRO: Python nao encontrado. Instale o Python 3.10+
    pause
    exit /b
)

if not exist ".venv" (
    echo  Criando ambiente virtual...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo  Instalando dependencias...
pip install -r requirements.txt -q

echo.
echo  Iniciando o servidor...
echo  Acesse no navegador: http://localhost:8000
echo.
echo  Atendente: http://localhost:8000/atendente
echo  Cozinha:   http://localhost:8000/cozinha
echo  Admin:     http://localhost:8000/admin
echo  Caixa:     http://localhost:8000/caixa
echo.
echo  Pressione Ctrl+C para encerrar
echo.

start "" "http://localhost:8000/admin"
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

pause
