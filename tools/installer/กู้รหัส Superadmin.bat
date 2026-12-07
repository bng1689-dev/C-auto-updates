@echo off
chcp 65001 >nul
set "VER="
if exist "%~dp0app\VERSION" set /p VER=<"%~dp0app\VERSION"
if defined VER (title CRIMES AUTO - Reset Superadmin v%VER%) else (title CRIMES AUTO - Reset Superadmin)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install.ps1" -ResetSuperadmin %*
if errorlevel 1 (
  echo.
  echo [X] Reset Superadmin failed - see messages above
  pause
)
