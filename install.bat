@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 goto use_python
py -3 installer\main.py >nul 2>&1
if errorlevel 1 goto launch_error
goto keep_window

:use_python
where python >nul 2>&1
if errorlevel 1 goto missing_python
python installer\main.py >nul 2>&1
if errorlevel 1 goto launch_error
goto keep_window

:missing_python
powershell.exe -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('Python 3 est requis pour installer Personal Cloud.','Personal Cloud') | Out-Null" >nul 2>&1
goto keep_window

:launch_error
powershell.exe -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('L''installateur n''a pas demarre. Consultez les journaux de l''application.','Personal Cloud') | Out-Null" >nul 2>&1

:keep_window
pause >nul
