@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist "NikkiPet-v1.0.0-Windows-x64.zip" goto check
copy /b /-y NikkiPet-v1.0.0-Windows-x64.zip.001+NikkiPet-v1.0.0-Windows-x64.zip.002+NikkiPet-v1.0.0-Windows-x64.zip.003+NikkiPet-v1.0.0-Windows-x64.zip.004+NikkiPet-v1.0.0-Windows-x64.zip.005+NikkiPet-v1.0.0-Windows-x64.zip.006+NikkiPet-v1.0.0-Windows-x64.zip.007+NikkiPet-v1.0.0-Windows-x64.zip.008+NikkiPet-v1.0.0-Windows-x64.zip.009+NikkiPet-v1.0.0-Windows-x64.zip.010+NikkiPet-v1.0.0-Windows-x64.zip.011+NikkiPet-v1.0.0-Windows-x64.zip.012+NikkiPet-v1.0.0-Windows-x64.zip.013+NikkiPet-v1.0.0-Windows-x64.zip.014 "NikkiPet-v1.0.0-Windows-x64.zip" >nul
if errorlevel 1 goto fail
:check
"%SystemRoot%\System32\certutil.exe" -hashfile "NikkiPet-v1.0.0-Windows-x64.zip" SHA256 | "%SystemRoot%\System32\findstr.exe" /i /x "1508f672153acbf7e15f7dd68a9bc4b05b7d56120fde2901d4d750d10f07b320" >nul
if errorlevel 1 goto fail
echo Verified. Extract NikkiPet-v1.0.0-Windows-x64.zip and open NikkiPet.exe.
popd
pause
exit /b 0
:fail
echo Missing parts or incorrect checksum. Download the complete repository again.
popd
pause
exit /b 1
