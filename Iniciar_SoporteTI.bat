@echo off
rem Alternativa sin compilar: ejecuta desde la carpeta si el PC ya tiene Python 3.10+.
cd /d "%~dp0"
powershell -NoProfile -Command "Start-Process pythonw -ArgumentList 'app.py' -Verb RunAs -WorkingDirectory '%~dp0'"
