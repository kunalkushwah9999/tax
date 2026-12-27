@echo off
setlocal
set "ROOT=%~dp0.."
if "%TAXDESK_PYTHON%"=="" (
  set "TAXDESK_PYTHON=python"
)
if "%TAXDESK_PORT%"=="" (
  set "TAXDESK_PORT=8795"
)
"%TAXDESK_PYTHON%" -I -B "%ROOT%\tools\run_dev.py" --port "%TAXDESK_PORT%" %*
exit /b %ERRORLEVEL%
