@echo off
setlocal
cd /d "%~dp0"
title Compilando TitanSlayer Owner.exe
set "PY=py -3"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% --version >nul 2>&1 || (echo Instala Python 3.10 o superior desde python.org y marca "Add to PATH". & goto :fail)

set "VENV=%TEMP%\titanslayer_build_env"
set "WORK=%TEMP%\titanslayer_build_work"
echo [1/4] Preparando entorno temporal...
%PY% -m venv "%VENV%" || goto :fail
set "VPY=%VENV%\Scripts\python.exe"
echo [2/4] Instalando dependencias (necesita Internet)...
"%VPY%" -m pip install --quiet --upgrade pip || goto :fail
"%VPY%" -m pip install --quiet -r requirements.txt pillow pyinstaller || goto :fail
echo [3/4] Generando icono...
if not exist "assets\titanslayer.ico" ("%VPY%" tools\make_icon.py || goto :fail)
echo [4/4] Compilando...
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --noconsole --name TitanSlayer_Owner ^
  --icon "%CD%\assets\titanslayer.ico" ^
  --distpath "%CD%" --workpath "%WORK%" --specpath "%WORK%" ^
  --add-data "%CD%\assets;assets" ^
  --add-data "%CD%\spawns;spawns" ^
  --add-data "%CD%\spawns_eliminados;spawns_eliminados" ^
  --add-data "%CD%\contadores;contadores" ^
  --add-data "%CD%\indicadores;indicadores" ^
  --add-data "%CD%\config.json;." ^
  --hidden-import=keyboard ^
  TitanSlayer_Owner.py || goto :fail

call :clean
echo.
echo LISTO: "%CD%\TitanSlayer_Owner.exe"
pause
exit /b 0

:fail
call :clean
echo.
echo La compilacion fallo. Revisa el mensaje de arriba.
pause
exit /b 1

:clean
rem Solo borra residuos de compilacion.
if exist "%VENV%" rmdir /s /q "%VENV%"
if exist "%WORK%" rmdir /s /q "%WORK%"
if exist build rmdir /s /q build
if exist "TitanSlayer_Owner.spec" del /q "TitanSlayer_Owner.spec"
for /d /r %%D in (__pycache__) do if exist "%%D" rmdir /s /q "%%D"
exit /b 0
