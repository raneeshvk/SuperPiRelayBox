@echo off
rem Install RelayBox or RelayBox Tester firmware over USB. Double-click this file, or drop a .uf2 onto it.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0flash_usb.ps1" %*
echo.
pause
