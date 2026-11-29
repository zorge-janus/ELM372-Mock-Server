@echo off
cd /d "%~dp0"
py -3 elm_mock.py --host 127.0.0.1 --port 35000
pause
