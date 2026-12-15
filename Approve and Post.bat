@echo off
title Approve and Post
cd /d "%~dp0"
set "FOLDER=%~1"
if "%FOLDER%"=="" (
  echo Drag a "..._social" folder onto this icon, or paste its full path below.
  set /p "FOLDER=Folder: "
)
set "FOLDER=%FOLDER:"=%"
echo Nothing is posted until you click Approve. Close this window when done.
python approve_and_post.py "%FOLDER%"
pause
