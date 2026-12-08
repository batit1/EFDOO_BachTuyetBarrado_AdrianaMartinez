@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual...
    python -m venv .venv
    if errorlevel 1 goto error
)
echo Instalando dependencias...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
echo Iniciando Invernadero...
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto error
exit /b 0
:error
echo No se pudo iniciar Invernadero. Revisa el error anterior.
exit /b 1
