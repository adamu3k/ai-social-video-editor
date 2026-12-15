@echo off
rem Builds "dist\AI Social Video Editor\AI Social Video Editor.exe"
cd /d "%~dp0"

for /f "delims=" %%F in ('where ffmpeg') do if not defined FFMPEG set "FFMPEG=%%F"
for /f "delims=" %%F in ('where ffprobe') do if not defined FFPROBE set "FFPROBE=%%F"
if not defined FFMPEG ( echo ffmpeg not found on PATH & pause & exit /b 1 )

python -m PyInstaller --noconfirm --clean --windowed ^
  --name "AI Social Video Editor" ^
  --icon assets\icon.ico ^
  --add-binary "%FFMPEG%;." ^
  --add-binary "%FFPROBE%;." ^
  --collect-all faster_whisper ^
  --collect-all ctranslate2 ^
  --collect-all onnxruntime ^
  --collect-all tokenizers ^
  --collect-data cv2 ^
  --collect-all webview ^
  --hidden-import clr ^
  --hidden-import anthropic ^
  --noupx ^
  --exclude-module matplotlib ^
  --exclude-module tkinter ^
  --exclude-module _tkinter ^
  app.py
if errorlevel 1 ( echo BUILD FAILED & pause & exit /b 1 )
echo.
echo Built: dist\AI Social Video Editor\AI Social Video Editor.exe
