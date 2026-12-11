@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 goto use_python
py -3 scripts\maintenance\server_control.py stop >nul 2>&1
if errorlevel 1 goto stop_error
goto keep_window

:use_python
where python >nul 2>&1
if errorlevel 1 goto missing_python
python scripts\maintenance\server_control.py stop >nul 2>&1
if errorlevel 1 goto stop_error
goto keep_window

:missing_python
powershell.exe -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('Python 3 est requis pour arreter le serveur.','Personal Cloud') | Out-Null" >nul 2>&1
goto keep_window

:stop_error
powershell.exe -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('Le serveur n''a pas pu etre arrete. Verifiez son etat dans l''application.','Personal Cloud') | Out-Null" >nul 2>&1

:keep_window
pause >nul
