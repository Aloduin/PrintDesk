@echo off
"%~dp0runtime\python.exe" -I -B -X utf8 "%~dp0app.py" %*
if errorlevel 1 pause
