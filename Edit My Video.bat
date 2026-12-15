@echo off
title AI Social Video Editor
cd /d "%~dp0"
set PYTHONWARNINGS=ignore

set "VIDEO=%~1"
if "%VIDEO%"=="" (
  echo Drag a video file onto this icon, or paste its full path below.
  set /p "VIDEO=Video file: "
)
set "VIDEO=%VIDEO:"=%"
if not exist "%VIDEO%" (
  echo File not found: %VIDEO%
  pause
  exit /b 1
)

echo.
set /p "TITLE=Title (press Enter to let AI write it): "
echo.

if "%TITLE%"=="" (
  python social_editor.py "%VIDEO%"
) else (
  python social_editor.py "%VIDEO%" --title "%TITLE%"
)
if errorlevel 1 (
  echo Something went wrong - see the messages above.
  pause
  exit /b 1
)

for %%F in ("%VIDEO%") do set "OUT=%%~dpnF_social"
echo.
echo Opening the approval page. Nothing is posted until you click Approve.
echo Close this window when you are done.
python approve_and_post.py "%OUT%"
pause
