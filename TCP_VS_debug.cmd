@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "PATH=%CD%\_app\runtime"
set "PYGAME_HIDE_SUPPORT_PROMPT=1"
if not exist "_app\runtime\python.exe" goto missing
if not exist "_app\runtime\python312._pth" goto missing
if not exist "_app\runtime\python312.zip" goto missing
if not exist "_app\main.py" goto missing
if not exist "_app\native\videogpu.dll" goto missing
".\_app\runtime\python.exe" -I -B -u ".\_app\main.py" %*
set "result=%errorlevel%"
popd
if "%result%"=="0" exit /b 0
goto failed

:missing
popd
set "result=1"
echo TCP Video Streamer is incomplete. Copy or extract the entire folder, including _app.
:failed
echo TCP Video Streamer stopped. Review the message above.
exit /b %result%
