@echo off
rem Builds the Windows app with the same recipe GitHub uses (build.py + app.spec):
rem   dist\AI Social Video Editor\AI Social Video Editor.exe   (and release\*.zip / setup.exe)
rem ffmpeg is downloaded automatically into .\bin the first time.
cd /d "%~dp0"
python -m pip install -q -r requirements.txt pyinstaller || ( echo pip install failed & pause & exit /b 1 )
python build.py || ( echo BUILD FAILED & pause & exit /b 1 )
echo.
echo Built: dist\AI Social Video Editor\AI Social Video Editor.exe
