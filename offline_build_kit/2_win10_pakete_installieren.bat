@echo off
REM Cupra-Dashboard-MK1 Offline-Build-Kit v1.0.2 - Schritt 2 von 3 (Windows, ohne Internet)
REM Optional: Pfad zu python.exe als Parameter (Datei auf diese .bat ziehen).
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "TEST=import struct,sys; sys.exit(0 if sys.version_info[:2]==(3,13) and struct.calcsize('P')==8 else 1)"
set "INSTALLIERT="

:suchen
set "PY="
if not "%~1"=="" call :pruefe "%~1"
call :pruefe python
call :pruefe py -3.13
call :pruefe "%LocalAppData%\Programs\Python\Python313\python.exe"
call :pruefe "%ProgramFiles%\Python313\python.exe"
call :pruefe "%SystemDrive%\Python313\python.exe"
for /f "tokens=2,*" %%A in ('reg query "HKCU\Software\Python\PythonCore\3.13\InstallPath" /v ExecutablePath 2^>nul ^| find "REG_SZ"') do call :pruefe "%%B"
for /f "tokens=2,*" %%A in ('reg query "HKLM\Software\Python\PythonCore\3.13\InstallPath" /v ExecutablePath 2^>nul ^| find "REG_SZ"') do call :pruefe "%%B"
if defined PY goto gefunden

echo [HINWEIS] Python 3.13 [64-Bit] wurde nicht gefunden.
echo.
echo Vorhandene Python-Installationen auf diesem PC:
py -0p 2>nul
where python 2>nul
echo.
if defined INSTALLIERT goto kein_python
set "SETUP="
for %%F in (offline_pakete\python-3.13.*-amd64.exe) do set "SETUP=%%F"
if not defined SETUP goto kein_installer
set "ANTWORT="
set /p "ANTWORT=Python 3.13 jetzt aus %SETUP% installieren? [J/N] "
if /i not "%ANTWORT%"=="J" goto kein_python
echo Installiere nur fuer diesen Benutzer, andere Python-Versionen bleiben erhalten ...
start "" /wait "%SETUP%" /passive InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_pip=1
set "INSTALLIERT=1"
goto suchen

:gefunden
echo Verwende: %PY%
if not exist "offline_pakete\SHA256SUMS.txt" goto fehlt
call %PY% _pruefen.py
if errorlevel 1 goto ende_fehler
if exist "venv" rmdir /s /q "venv"
call %PY% -m venv venv
if errorlevel 1 goto ende_fehler
"venv\Scripts\python.exe" -m pip install --no-index --find-links "offline_pakete" -r "paketliste.txt" --disable-pip-version-check
if errorlevel 1 goto ende_fehler
echo.
echo FERTIG. Naechster Schritt: 3_win10_exe_aus_zip_bauen.bat
pause
exit /b 0

:pruefe
if defined PY exit /b 0
call %* -c "%TEST%" >nul 2>nul
if not errorlevel 1 set "PY=%*"
exit /b 0

:kein_installer
echo Im Ordner offline_pakete liegt kein Python-Installer.
echo Bitte "Windows installer (64-bit)" fuer Python 3.13.17 von python.org laden
echo und in den Ordner offline_pakete legen, danach erneut starten.
goto ende_fehler
:kein_python
echo Bitte Python 3.13 [64-Bit] installieren und danach erneut starten.
goto ende_fehler
:fehlt
echo [FEHLER] Ordner offline_pakete ist unvollstaendig. Bitte Schritt 1 auf dem Mac ausfuehren.
:ende_fehler
echo.
echo [FEHLER] Abgebrochen - siehe Meldungen oben.
pause
exit /b 1
