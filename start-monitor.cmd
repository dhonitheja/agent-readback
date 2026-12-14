@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -c "from examples.healthcare.monitor import create_app; create_app()" >nul 2>&1
if errorlevel 1 (
    "%PY%" -m pip install -e ".[monitor]" || goto failed
)
"%PY%" -m examples.healthcare.launch %* || goto failed
popd
exit /b 0
:failed
popd
exit /b 1

