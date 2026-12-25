@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "ZIP=Dandan_PRO_1.1.0_Win64.zip"
if exist "%ZIP%" goto verify
copy /b package\part.01+package\part.02+package\part.03+package\part.04+package\part.05+package\part.06+package\part.07+package\part.08+package\part.09+package\part.10+package\part.11 "%ZIP%" >nul || goto failed
:verify
powershell.exe -NoProfile -NonInteractive -Command "if ((Get-FileHash -LiteralPath $env:ZIP -Algorithm SHA256 -ErrorAction Stop).Hash -ne '4fc5578c9fb31cfff6266ea6cb7772798c30e856704312ba8aa85a06f756dc61') { exit 1 }" || goto failed
echo Verified: %ZIP%
pause
exit /b 0
:failed
echo Failed. Do not use an unverified ZIP. Extract all source files to a fresh folder and retry.
pause
exit /b 1
