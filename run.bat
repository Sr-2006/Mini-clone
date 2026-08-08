@echo off
title Web Crawler & Mini Search Engine
cd /d "%~dp0"
echo Starting Web Crawler ^& Mini Search Engine...
python main.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Application failed to start. Make sure Python is installed.
    pause
)
