@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>&1 && (py -3 get_assets.py) || (python get_assets.py)
pause
