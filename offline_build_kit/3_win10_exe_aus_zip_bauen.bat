@echo off
REM Cupra-Dashboard-MK1 Offline-Build-Kit v1.0.2 - Schritt 3 von 3 (Windows, ohne Internet)
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist "venv\Scripts\python.exe" goto fehlt
"venv\Scripts\python.exe" _bauen.py
set "ERGEBNIS=%errorlevel%"
echo.
pause
exit /b %ERGEBNIS%

:fehlt
echo [FEHLER] venv fehlt. Bitte zuerst 2_win10_pakete_installieren.bat ausfuehren.
pause
exit /b 1
