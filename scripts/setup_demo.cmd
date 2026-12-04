@echo off
setlocal
if not defined PYTHON set "PYTHON=python"
"%PYTHON%" -X utf8 "%~dp0setup_demo.py" %*
exit /b %errorlevel%
