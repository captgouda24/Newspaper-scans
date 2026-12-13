@echo off
rem nd-worker launcher for Windows: runs nd_worker.py with the worker's own Python environment.
rem Usage: nd-worker.cmd run ^| status ^| stop ^| update
rem Installed as <ND_HOME>\nd-worker.cmd (ND_HOME is then the folder holding it); in the archive it sits beside nd_worker.py.
setlocal
set "HERE=%~dp0"
if "%HERE:~-1%"=="\" set "HERE=%HERE:~0,-1%"
if exist "%HERE%\nd_worker.py" (
  set "APP=%HERE%"
  if "%ND_HOME%"=="" set "ND_HOME=%USERPROFILE%\.nd-worker"
) else (
  if "%ND_HOME%"=="" set "ND_HOME=%HERE%"
)
if not exist "%HERE%\nd_worker.py" set "APP=%ND_HOME%\app"
set "PY=%ND_HOME%\venv\Scripts\python.exe"
if not exist "%PY%" (
  echo The worker's Python environment is missing: %PY%. Run the install command again.
  exit /b 1
)
"%PY%" "%APP%\nd_worker.py" %*
exit /b %ERRORLEVEL%
