@echo off
echo ========================================
echo Zip Browser - Environment Setup
echo ========================================
echo.

echo [1/2] Installing uv...
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

echo.
echo [2/2] Creating virtual environment and installing dependencies...
%USERPROFILE%\.local\bin\uv venv
%USERPROFILE%\.local\bin\uv pip install -r requirements.txt

echo.
echo ========================================
echo Setup complete!
echo Run run.bat to start the program
echo ========================================
pause
