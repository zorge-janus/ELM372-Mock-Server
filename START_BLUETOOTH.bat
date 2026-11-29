@echo off
setlocal
cd /d "%~dp0"
set /p "COMPORT=Incoming Bluetooth COM port (example COM9): "
if "%COMPORT%"=="" exit /b 1
py -3 elm_mock.py --serial "%COMPORT%"
pause
