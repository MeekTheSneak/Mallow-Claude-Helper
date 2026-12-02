@echo off
rem Puts a Mallow icon on your desktop. Run it again if you move this folder.
rem No parenthesised blocks hold a path: a ")" in the folder name, such as "Program Files (x86)", would end them early.
cd /d "%~dp0"
set "MALLOW_DIR=%~dp0"
set "PYCMD="
if exist "%~dp0python\python.exe" goto :bundled
for %%C in ("py -3" python) do (
  if not defined PYCMD %%~C -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul && set "PYCMD=%%~C"
)
if not defined PYCMD goto :nopython
goto :run
:bundled
set "PYCMD=%~dp0python\python.exe"
if exist "%~dp0.unblocked" goto :runbundled
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath $env:MALLOW_DIR -Recurse -File | Unblock-File" >nul 2>nul && echo ok> "%~dp0.unblocked"
goto :runbundled
:run
%PYCMD% -m mallow --add-to-desktop
goto :done
:runbundled
"%PYCMD%" -m mallow --add-to-desktop
:done
if not defined MALLOW_NO_PAUSE pause
exit /b 0
:nopython
echo Mallow needs Python 3.9 or newer, and none was found.
echo Install it from python.org (tick "Add python.exe to PATH"), or download the Windows zip from the Releases page: it has Python inside.
if not defined MALLOW_NO_PAUSE pause
exit /b 1
