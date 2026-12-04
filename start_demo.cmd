@echo off
setlocal
if defined PYTHON goto use_python
py -3.10 -c "import sys" >nul 2>&1
if errorlevel 1 goto use_path
py -3.10 -X utf8 "%~dp0start_demo.py" %*
goto finish

:use_path
set "PYTHON=python"

:use_python
"%PYTHON%" -X utf8 "%~dp0start_demo.py" %*

:finish
set "STATUS=%ERRORLEVEL%"
if "%STATUS%"=="130" exit /b 130
if not "%STATUS%"=="0" pause
exit /b %STATUS%
