@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "ERRORLEVEL="
pushd "%~dp0" || exit /b 1
set "DBNAVI_PY="
python -E -s -c "import sys,sqlite3,tkinter;sys.exit(sys.version_info[:2] < (3,11) or sqlite3.sqlite_version_info < (3,37,0))" >nul 2>&1
if "%ERRORLEVEL%"=="0" set "DBNAVI_PY=python"
if defined DBNAVI_PY goto ready
py -3 -E -s -c "import sys,sqlite3,tkinter;sys.exit(sys.version_info[:2] < (3,11) or sqlite3.sqlite_version_info < (3,37,0))" >nul 2>&1
if "%ERRORLEVEL%"=="0" set "DBNAVI_PY=py -3"
if defined DBNAVI_PY goto ready
echo DBNavi Studio needs Python 3.11 or newer with Tk and SQLite 3.37 or newer.
goto failed

:ready
if /i "%~1"=="--check" goto check
%DBNAVI_PY% -E -s -m dbnavi.studio_launcher
if not "%ERRORLEVEL%"=="0" goto failed
goto done

:check
%DBNAVI_PY% -E -s -m scripts.verify_studio_demo
if not "%ERRORLEVEL%"=="0" goto failed
%DBNAVI_PY% -E -s -m scripts.verify_studio_launcher
if not "%ERRORLEVEL%"=="0" goto failed
echo PASS Studio source checks.
goto done

:failed
echo See docs\STUDIO_DEMO.ko.md for help.
if /i not "%~1"=="--check" if not defined CI pause
popd
exit /b 1

:done
popd
exit /b 0
