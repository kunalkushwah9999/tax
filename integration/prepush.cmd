@echo off
setlocal
rem TaxDesk DEV-11 Local Pre-Push Gate (pure cmd.exe, no external shell tools, Python stdlib only)
rem Usage: integration\prepush.cmd [--allow-dirty] [--skip-tests] [--json]

for %%I in ("%~dp0..") do set "REPO_ROOT=%%~fI"

set "TAXDESK_PY="
if defined TAXDESK_PYTHON (
  "%TAXDESK_PYTHON%" -I -c "import sys; raise SystemExit(0)" >nul 2>&1
  if not errorlevel 1 set "TAXDESK_PY=%TAXDESK_PYTHON%"
)

if not defined TAXDESK_PY (
  if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
    "%LOCALAPPDATA%\Python\bin\python.exe" -I -c "import sys; raise SystemExit(0)" >nul 2>&1
    if not errorlevel 1 set "TAXDESK_PY=%LOCALAPPDATA%\Python\bin\python.exe"
  )
)

for %%V in (Python314 Python313 Python312 Python311 Python310) do (
  if not defined TAXDESK_PY (
    if exist "%LOCALAPPDATA%\Programs\Python\%%V\python.exe" (
      "%LOCALAPPDATA%\Programs\Python\%%V\python.exe" -I -c "import sys; raise SystemExit(0)" >nul 2>&1
      if not errorlevel 1 set "TAXDESK_PY=%LOCALAPPDATA%\Programs\Python\%%V\python.exe"
    )
  )
  if not defined TAXDESK_PY (
    if exist "%PROGRAMFILES%\%%V\python.exe" (
      "%PROGRAMFILES%\%%V\python.exe" -I -c "import sys; raise SystemExit(0)" >nul 2>&1
      if not errorlevel 1 set "TAXDESK_PY=%PROGRAMFILES%\%%V\python.exe"
    )
  )
)

if not defined TAXDESK_PY (
  for /f "delims=" %%P in ('py -3 -I -c "import sys; print(sys.executable)" 2^>nul') do (
    if exist "%%~P" set "TAXDESK_PY=%%~P"
  )
)

if not defined TAXDESK_PY (
  python -I -c "import sys; raise SystemExit(1 if 'WindowsApps' in sys.executable else 0)" >nul 2>&1
  if not errorlevel 1 (
    for /f "delims=" %%P in ('python -I -c "import sys; print(sys.executable)" 2^>nul') do (
      if exist "%%~P" set "TAXDESK_PY=%%~P"
    )
  )
)

if not defined TAXDESK_PY (
  echo [TaxDesk] ERROR: Python 3.10+ interpreter not found. Set TAXDESK_PYTHON or install Python.
  echo PREPUSH: FAIL
  exit /b 1
)

"%TAXDESK_PY%" -I -B "%REPO_ROOT%\integration\prepush.py" %*
exit /b %errorlevel%
