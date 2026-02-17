@echo off
chcp 65001 >nul
echo Building ZipBrowser...
pyinstaller --clean ZipBrowser.spec
echo Done!
pause
