@echo off
rem Starts Mallow. The Windows zip carries its own Python in the python folder next to this file.
rem Without it, any Python 3.9 or newer on the PATH will do.
cd /d "%~dp0"
set "MALLOW_DIR=%~dp0"
set "PYCMD="
if exist "%~dp0python\pythonw.exe" goto :bundled
for %%C in ("pyw -3" pythonw "py -3" python) do (
  if not defined PYCMD %%~C -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul && set "PYCMD=%%~C"
)
if not defined PYCMD goto :nopython
start "" /min %PYCMD% -m mallow --log "%USERPROFILE%\.mallow\launch.log"
exit /b 0
:bundled
rem Windows marks downloaded files "from the internet", which stops the window library loading.
rem Clearing that mark on Mallow's own files is a one-time step, remembered only once it works.
if not exist "%~dp0.unblocked" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath $env:MALLOW_DIR -Recurse -File | Unblock-File" >nul 2>nul && echo ok> "%~dp0.unblocked"
)
start "" "%~dp0python\pythonw.exe" -m mallow --log "%USERPROFILE%\.mallow\launch.log"
exit /b 0
:nopython
echo Mallow needs Python 3.9 or newer, and none was found.
echo Install it from python.org (tick "Add python.exe to PATH"), or download the Windows zip from the Releases page: it has Python inside.
if not defined MALLOW_NO_PAUSE pause
exit /b 1
