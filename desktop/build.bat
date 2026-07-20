@echo off
setlocal enabledelayedexpansion

echo ============================================
echo  Claude Bridge Manager - Build Script
echo ============================================
echo.

cd /d "%~dp0"

echo [1/3] Installing dependencies...
call pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: pip install failed
    pause
    exit /b 1
)

echo.
echo [2/3] Cleaning old builds...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
del "Claude Bridge Manager.spec" 2>nul

echo.
echo [3/3] Building with PyInstaller...
pyinstaller ^
    --onefile ^
    --windowed ^
    --name "Claude Bridge Manager" ^
    --add-data "%~dp0tabs;tabs" ^
    --hidden-import customtkinter ^
    --hidden-import requests ^
    --hidden-import urllib3 ^
    --hidden-import json ^
    --hidden-import threading ^
    --hidden-import webbrowser ^
    --hidden-import tkinter ^
    --hidden-import tkinter.filedialog ^
    --collect-data customtkinter ^
    --distpath "%USERPROFILE%\Desktop" ^
    --workpath build ^
    --specpath build ^
    app.py

if errorlevel 1 (
    echo.
    echo ERROR: Build failed.
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Build Complete!
echo  Output: %USERPROFILE%\Desktop\Claude Bridge Manager.exe
echo ============================================
echo.
echo Place the exe on your Desktop. On first launch, it will:
echo   1. Look for bridge.conf next to the exe ^(or auto-detect fsAgntSet^)
echo   2. Auto-create bridge.conf for future launches
echo.
pause
