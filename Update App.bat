@echo off
rem Rebuilds the app and installs it. Output goes to rebuild_log.txt
cd /d "%~dp0"
echo Building AI Social Video Editor... this takes a few minutes.
echo Details are written to rebuild_log.txt
echo ===== BUILD %date% %time% ===== > rebuild_log.txt
call build_exe.bat < nul >> rebuild_log.txt 2>&1
if errorlevel 1 ( echo BUILD FAILED - see rebuild_log.txt & echo ===== RESULT: BUILD FAILED >> rebuild_log.txt & pause & exit /b 1 )
echo ===== INSTALL ===== >> rebuild_log.txt
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" >> rebuild_log.txt 2>&1
if errorlevel 1 ( echo INSTALL FAILED - see rebuild_log.txt & echo ===== RESULT: INSTALL FAILED >> rebuild_log.txt & pause & exit /b 1 )
echo ===== RESULT: OK >> rebuild_log.txt
echo Done! The new version is installed. Open it from the Start menu or Desktop.
pause
