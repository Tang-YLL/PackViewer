@echo off
echo ========================================
echo 压缩包浏览器 - 环境安装脚本
echo ========================================
echo.

echo [1/2] 安装uv...
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

echo.
echo [2/2] 创建虚拟环境并安装依赖...
%USERPROFILE%\.local\bin\uv venv
%USERPROFILE%\.local\bin\uv pip install -r requirements.txt

echo.
echo ========================================
echo 安装完成!
echo 运行 run.bat 启动程序
echo ========================================
pause
