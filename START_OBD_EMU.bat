@echo off
cd /d "%~dp0"
set /p COMPORT=Incoming Bluetooth COM port (e.g. COM9): 
if "%COMPORT%"=="" exit /b 1
py -3 elm_mock.py --scenario obd-emu --serial "%COMPORT%"
pause
