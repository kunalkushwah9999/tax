@echo off
setlocal
rem TaxDesk Stage A One-Click Runner (pure cmd.exe, no external shell tools, Python stdlib only)
rem Usage: integration\run_taxdesk.cmd [--test-only] [--skip-tests]

set "MODE=ALL"
if /I "%~1"=="--test-only" set "MODE=TEST_ONLY"
if /I "%~1"=="--skip-tests" set "MODE=SERVER_ONLY"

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
  exit /b 1
)

echo [TaxDesk] Python: %TAXDESK_PY%
echo [TaxDesk] Repo:   %REPO_ROOT%

if /I "%MODE%"=="SERVER_ONLY" goto after_tests

echo [TaxDesk] Running full offline test suite (16 suites)...
"%TAXDESK_PY%" -I -B "%REPO_ROOT%\integration\run_all_tests.py"
if errorlevel 1 (
  echo [TaxDesk] ERROR: Test runner failed; server will not start.
  exit /b 1
)

:after_tests
if /I "%MODE%"=="TEST_ONLY" exit /b 0

if not defined TAXDESK_PORT set "TAXDESK_PORT=8790"
if not defined TAXDESK_DB set "TAXDESK_DB=%REPO_ROOT%\tmp\taxdesk_local.db"
if /I not "%TAXDESK_DB%"==":memory:" for %%D in ("%TAXDESK_DB%") do if not exist "%%~dpD." mkdir "%%~dpD"
echo [TaxDesk] Status: DRAFT_UNAPPROVED (0 of 30 golden and 0 of 12 ITR cases approved; all claims false)
echo [TaxDesk] Starting HTTP + Engine + Web UI server on http://127.0.0.1:%TAXDESK_PORT%/
echo [TaxDesk] Press Ctrl+C to stop.
"%TAXDESK_PY%" -I -B "%REPO_ROOT%\integration\platform\server.py" --host 127.0.0.1 --port %TAXDESK_PORT% --db "%TAXDESK_DB%"
exit /b %errorlevel%
