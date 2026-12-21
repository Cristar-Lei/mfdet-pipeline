@echo off
setlocal
cd /d "%~dp0"

where pwsh >nul 2>nul
if not errorlevel 1 (
    pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\ops\start-docker.ps1" %*
) else (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\ops\start-docker.ps1" %*
)

set "MFDET_EXIT=%ERRORLEVEL%"
if not "%MFDET_EXIT%"=="0" (
    echo.
    echo MFDet startup failed. Review the message above.
    pause
)
exit /b %MFDET_EXIT%
