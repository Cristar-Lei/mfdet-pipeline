@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0configure-llm.ps1" %*
exit /b %ERRORLEVEL%
