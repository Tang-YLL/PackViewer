@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================
echo   自签名证书工具
echo ========================================
echo.

set PFX_FILE=sign_cert.pfx
set CERT_NAME=ZipBrowser
set CERT_PASSWORD=ZipBrowser2024

:: 检查是否已有证书
if exist %PFX_FILE% (
    echo [!] 证书已存在: %PFX_FILE%
    echo [1] 使用现有证书签名
    echo [2] 重新生成证书
    echo [3] 退出
    set /p choice="请选择: "

    if "!choice!"=="1" goto :sign
    if "!choice!"=="2" goto :create
    if "!choice!"=="3" exit /b 0
)

:create
echo.
echo [*] 生成自签名证书...

:: 使用 PowerShell 生成证书
powershell -Command "$cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject 'CN=%CERT_NAME%' -CertStoreLocation 'Cert:\CurrentUser\My' -KeyExportPolicy Exportable -KeyLength 2048 -NotAfter (Get-Date).AddYears(5); $pwd = ConvertTo-SecureString -String '%CERT_PASSWORD%' -Force -AsPlainText; Export-PfxCertificate -Cert $cert -FilePath '%PFX_FILE%' -Password $pwd; Write-Host '[OK] 证书已生成: %PFX_FILE%'"

if not exist %PFX_FILE% (
    echo [!] 证书生成失败
    pause
    exit /b 1
)

:sign
echo.
echo [*] 查找 exe 文件...

:: 查找 dist 目录下的 exe
set EXE_FILE=
for %%f in (dist\ZipBrowser*.exe) do (
    set EXE_FILE=%%f
)

if not exist "%EXE_FILE%" (
    echo [!] 未找到 exe 文件，请先运行 build.bat
    pause
    exit /b 1
)

echo [*] 找到: %EXE_FILE%
echo [*] 正在签名...

:: 使用 signtool 签名
where signtool >nul 2>&1
if %errorlevel%==0 (
    signtool sign /f %PFX_FILE% /p %CERT_PASSWORD% /t http://timestamp.digicert.com /fd sha256 "%EXE_FILE%"
) else (
    :: 尝试使用 PowerShell 签名
    powershell -Command "$pwd = ConvertTo-SecureString -String '%CERT_PASSWORD%' -Force -AsPlainText; $cert = Get-PfxData -FilePath '%PFX_FILE%' -Password $pwd; Set-AuthenticodeSignature -FilePath '%EXE_FILE%' -Certificate $cert.EndEntityCertificates[0] -TimestampServer 'http://timestamp.digicert.com' -HashAlgorithm SHA256"
)

if %errorlevel%==0 (
    echo.
    echo [OK] 签名成功!
    echo [*] 文件: %EXE_FILE%
    echo.
    echo 注意: 自签名证书需要用户手动信任才能消除警告
    echo 步骤: 右键 exe -^> 属性 -^> 数字签名 -^> 详细信息 -^> 安装证书
) else (
    echo [!] 签名失败
)

pause
