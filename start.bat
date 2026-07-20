@echo off
title Claude Bridge Server
cd /d "%~dp0server"
echo Starting Claude Bridge Session Server...
echo.
python main.py
pause
