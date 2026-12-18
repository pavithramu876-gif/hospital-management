@echo off
title CarePoint Hospital - Database Setup
echo ========================================================
echo   CarePoint Hospital - Database Setup Wizard
echo ========================================================
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python setup_db.py
pause
