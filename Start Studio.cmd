@echo off
setlocal
pushd "%~dp0" || exit /b 1
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 (
    py -3 -B app.py
    goto finish
)
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 (
    echo AI Literary Studio needs Python 3.11 or newer. See README.md.
    pause
    popd
    exit /b 2
)
python -B app.py
:finish
set "result=%errorlevel%"
if not "%result%"=="0" pause
popd
exit /b %result%
