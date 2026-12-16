@echo off
rem Command-line build for WOTCStrategyExport (no ModBuddy needed).
rem Usage: build.cmd [default|debug]
set CFG=%1
if "%CFG%"=="" set CFG=default
rem Avoid PowerShell 7 module paths leaking into Windows PowerShell 5.1 (breaks Get-FileHash)
set PSModulePath=
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0.scripts\build.ps1" -srcDirectory "%~dp0." -sdkPath "D:\SteamLibrary\steamapps\common\XCOM 2 War of the Chosen SDK" -gamePath "D:\SteamLibrary\steamapps\common\XCOM 2\XCom2-WarOfTheChosen" -config %CFG%
exit /b %ERRORLEVEL%
