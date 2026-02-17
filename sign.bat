@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================
echo   Code Signing Tool
echo ========================================
echo.

set PFX_FILE=sign_cert.pfx
set CERT_NAME=ZipBrowser
set CERT_PASSWORD=ZipBrowser2024

if exist %PFX_FILE% (
    echo [!] Certificate exists: %PFX_FILE%
    echo [1] Sign with existing cert
    echo [2] Recreate certificate
    echo [3] Exit
    set /p choice="Select: "

    if "!choice!"=="1" goto :sign
    if "!choice!"=="2" goto :create
    if "!choice!"=="3" exit /b 0
)

:create
echo.
echo [*] Creating self-signed certificate...

powershell -Command "$cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject 'CN=%CERT_NAME%' -CertStoreLocation 'Cert:\CurrentUser\My' -KeyExportPolicy Exportable -KeyLength 2048 -NotAfter (Get-Date).AddYears(5); $pwd = ConvertTo-SecureString -String '%CERT_PASSWORD%' -Force -AsPlainText; Export-PfxCertificate -Cert $cert -FilePath '%PFX_FILE%' -Password $pwd; Write-Host '[OK] Certificate created: %PFX_FILE%'"

if not exist %PFX_FILE% (
    echo [!] Failed to create certificate
    pause
    exit /b 1
)

:sign
echo.
echo [*] Looking for exe file...

set EXE_FILE=
for %%f in (dist\ZipBrowser*.exe) do (
    set EXE_FILE=%%f
)

if not exist "%EXE_FILE%" (
    echo [!] Exe file not found. Run build.bat first.
    pause
    exit /b 1
)

echo [*] Found: %EXE_FILE%
echo [*] Signing...

where signtool >nul 2>&1
if %errorlevel%==0 (
    signtool sign /f %PFX_FILE% /p %CERT_PASSWORD% /t http://timestamp.digicert.com /fd sha256 "%EXE_FILE%"
) else (
    powershell -Command "$pwd = ConvertTo-SecureString -String '%CERT_PASSWORD%' -Force -AsPlainText; $cert = Get-PfxData -FilePath '%PFX_FILE%' -Password $pwd; Set-AuthenticodeSignature -FilePath '%EXE_FILE%' -Certificate $cert.EndEntityCertificates[0] -TimestampServer 'http://timestamp.digicert.com' -HashAlgorithm SHA256"
)

if %errorlevel%==0 (
    echo.
    echo [OK] Signing successful!
    echo [*] File: %EXE_FILE%
    echo.
    echo Note: Self-signed cert requires manual trust.
    echo Steps: Right-click exe - Properties - Digital Signatures - Details - Install Certificate
) else (
    echo [!] Signing failed
)

pause
