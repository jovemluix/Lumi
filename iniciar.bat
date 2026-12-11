@echo off
title Lumi
cd /d "%~dp0"
echo.
echo  Lumi - banco de imagens
echo  ======================
echo.
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% --version >nul 2>nul || goto sem_python
if not exist ".venv\Scripts\python.exe" (
  echo Preparando o ambiente, so na primeira vez...
  %PY% -m venv .venv || goto erro
)
set "PY=.venv\Scripts\python.exe"
echo Conferindo as bibliotecas...
%PY% -m pip install -q --disable-pip-version-check -r requirements.txt || goto erro
%PY% scripts\baixar_modelo.py || goto erro
if not exist ".env" copy ".env.exemplo" ".env" >nul
echo.
echo  Pronto! Abrindo http://localhost:8000
echo  Para desligar, feche esta janela.
echo.
start "" cmd /c "timeout /t 6 >nul & start http://localhost:8000"
%PY% -m uvicorn app.web:app --host 127.0.0.1 --port 8000
goto fim
:sem_python
echo O Python nao foi encontrado.
echo Instale o Python 3.12 ou 3.13 em https://www.python.org/downloads/
echo e marque a opcao "Add python.exe to PATH" na instalacao.
pause
goto fim
:erro
echo.
echo Algo deu errado. Tire um print desta janela e mande para o suporte.
pause
:fim
