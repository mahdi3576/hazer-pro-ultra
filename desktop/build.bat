@echo off
setlocal
cd /d "%~dp0.."
echo [1/4] Checking Python...
where py >nul 2>nul
if %errorlevel%==0 (set PY=py -3) else (set PY=python)
%PY% --version
if errorlevel 1 goto failed
echo [2/4] Installing dependencies...
%PY% -m pip install --upgrade pip
%PY% -m pip install -r desktop\requirements.txt
if errorlevel 1 goto failed
echo [3/4] Building Windows executable...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name HAZER-Pro-Ultra --collect-all playwright desktop\hazer_bot.py
if errorlevel 1 goto failed
echo [4/4] Build complete.
echo EXE: dist\HAZER-Pro-Ultra.exe
echo NOTE: Microsoft Edge must be installed. First launch requires network access for supported messaging web interfaces.
pause
exit /b 0
:failed
echo.
echo Build failed. Review the error above.
pause
exit /b 1
