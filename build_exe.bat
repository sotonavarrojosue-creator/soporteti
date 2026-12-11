@echo off
rem Genera SoporteTI.exe PORTABLE (un solo archivo, no se instala, no escribe en el registro).
rem Se ejecuta UNA vez en un PC con Python 3.10+; el .exe resultante se copia a un pendrive y corre en cualquier Windows 10/11.
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller || goto :err
python -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name SoporteTI app.py || goto :err
echo.
echo Listo: dist\SoporteTI.exe  (copialo al pendrive; pide permisos de administrador al abrir)
pause
exit /b 0
:err
echo Fallo la compilacion. Revisa que Python este en el PATH.
pause
exit /b 1
