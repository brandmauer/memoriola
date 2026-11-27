@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

set PY=
where py >nul 2>&1 && set PY=py -3
if not defined PY (where python >nul 2>&1 && set PY=python)
if not defined PY (
    echo Python 3.10 или новее не найден. Установите его с python.org и запустите этот файл снова.
    pause
    exit /b 1
)

set GED=%~1
if "%GED%"=="" if exist "project\family.ged" set GED=project\family.ged
if "%GED%"=="" (
    echo Перетащите файл .ged или .zip из Webtrees на build_site.bat
    echo или положите экспорт в project\family.ged
    pause
    exit /b 1
)

set CFG=
if exist "project\config.ini" set CFG=--config project\config.ini
%PY% "tools\build.py" --gedcom "%GED%" --out site --clean %CFG%
if errorlevel 2 (
    echo.
    echo Сборка не выполнена.
    pause
    exit /b 2
)
start "" "site\index.html"
echo.
pause
