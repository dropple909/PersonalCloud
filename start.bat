@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 goto use_python
py -3 scripts\maintenance\server_control.py start >nul 2>&1
if errorlevel 1 goto launch_error
goto keep_window

:use_python
where python >nul 2>&1
if errorlevel 1 goto missing_python
python scripts\maintenance\server_control.py start >nul 2>&1
if errorlevel 1 goto launch_error
goto keep_window

:missing_python
powershell.exe -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('Python 3 est requis. Lancez d''abord l''installation de Personal Cloud.','Personal Cloud') | Out-Null" >nul 2>&1
goto keep_window

:launch_error
powershell.exe -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('Le serveur n''a pas demarre. Verifiez son etat dans l''application.','Personal Cloud') | Out-Null" >nul 2>&1

:keep_window
pause >nul
