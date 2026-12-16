@echo off
rem Enable WOTCStrategyExport in DefaultModOptions.ini (with backup) and start XCOM 2 WOTC directly.
rem Steam must be running. Do not start the game via the CN launcher: it rewrites the mod list.
set PSModulePath=
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\Launch-WithExport.ps1" %*
if errorlevel 1 pause
