@echo off
setlocal
cd /d "%~dp0.."
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 desktop\hazer_bot.py
) else (
  python desktop\hazer_bot.py
)
if errorlevel 1 (
  echo.
  echo HAZER could not start. Install Python and run: pip install -r desktop\requirements.txt
  pause
)
endlocal
