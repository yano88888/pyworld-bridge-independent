@echo off
cd /d "%~dp0"
call npm ci --prefix bridge --omit=optional --ignore-scripts --no-audit --no-fund
if errorlevel 1 pause
