@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 hazer_bot.py
) else (
  python hazer_bot.py
)
if errorlevel 1 (
  echo.
  echo HAZER could not start. Install Python and run: pip install -r requirements.txt
  pause
)
endlocal
