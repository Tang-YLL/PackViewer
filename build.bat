@echo off
chcp 65001 >nul
echo Building ZipBrowser...
.venv\Scripts\pyinstaller.exe --clean ZipBrowser.spec
echo Done!
pause
