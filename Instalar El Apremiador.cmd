@echo off
rem El Apremiador: instalador para Windows (doble clic).
rem Autor: Fernando Jesus Hernandez Ruiz, Tecnico de Administracion General, Ayuntamiento de Benalmadena.
if not exist "%~dp0instalar.ps1" (
  echo.
  echo  Primero descomprime el ZIP completo: clic derecho, "Extraer todo".
  echo  Despues abre "Instalar El Apremiador.cmd" desde la carpeta extraida.
  echo.
  pause
  exit /b 1
)
start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0instalar.ps1"
