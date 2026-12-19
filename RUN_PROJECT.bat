@echo off
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
echo === Step 1 of 2: prepare the time series ===
%PY% src\prepare_series.py || goto failed
echo.
echo === Step 2 of 2: run the validation cases ===
%PY% src\run_validation.py || goto failed
echo.
echo Finished. Open output\clean_series.csv to see the clean series.
pause
exit /b 0
:failed
echo.
echo Something went wrong. Read the message above. Python 3.8 or newer is required.
pause
exit /b 1
