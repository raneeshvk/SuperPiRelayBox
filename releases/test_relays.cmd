@echo off
rem Check that each relay of a RelayBox can be switched over UDP. Double-click, or: test_relays.cmd 10.1.20.31
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0test_relays.ps1" %*
echo.
pause
