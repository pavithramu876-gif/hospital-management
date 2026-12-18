@echo off
title CarePoint Hospital Server
echo ========================================================
echo   Starting CarePoint Hospital Management System
echo ========================================================
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python app.py
pause
