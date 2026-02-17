@echo off
chcp 65001 >nul

echo ========================================
echo   Building ZipBrowser
echo ========================================
echo.

echo [*] Running PyInstaller...
.venv\Scripts\pyinstaller.exe --clean ZipBrowser.spec
if %errorlevel% neq 0 (
    echo [!] Build failed!
    pause
    exit /b 1
)

echo.
echo [*] Looking for exe file...
set EXE_FILE=
for %%f in (dist\ZipBrowser*.exe) do (
    set EXE_FILE=%%f
)

if not exist "%EXE_FILE%" (
    echo [!] Exe file not found!
    pause
    exit /b 1
)

echo [*] Found: %EXE_FILE%

:: Check if certificate exists
if exist sign_cert.pfx (
    echo.
    echo [*] Signing with existing certificate...

    where signtool >nul 2>&1
    if %errorlevel%==0 (
        signtool sign /f sign_cert.pfx /p ZipBrowser2024 /t http://timestamp.digicert.com /fd sha256 "%EXE_FILE%"
    ) else (
        powershell -Command "$pwd = ConvertTo-SecureString -String 'ZipBrowser2024' -Force -AsPlainText; $cert = Get-PfxData -FilePath 'sign_cert.pfx' -Password $pwd; Set-AuthenticodeSignature -FilePath '%EXE_FILE%' -Certificate $cert.EndEntityCertificates[0] -TimestampServer 'http://timestamp.digicert.com' -HashAlgorithm SHA256"
    )

    if %errorlevel%==0 (
        echo [OK] Signed successfully!
    ) else (
        echo [!] Signing failed (but build succeeded)
    )
) else (
    echo.
    echo [!] Certificate not found: sign_cert.pfx
    echo [!] Run sign.bat first to create certificate
)

echo.
echo ========================================
echo   Build Complete
echo ========================================
echo [*] Output: %EXE_FILE%
echo.
pause
