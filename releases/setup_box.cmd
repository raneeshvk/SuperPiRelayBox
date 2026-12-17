@echo off
rem Set a RelayBox's IP address, subnet mask, gateway and MAC over Ethernet. Double-click this file.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_box.ps1" %*
echo.
pause
