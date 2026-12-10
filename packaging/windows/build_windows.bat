@echo off
chcp 65001 >nul
rem 双击即可一键打包 Windows 安装包，产物在 build\installer\
cd /d "%~dp0\..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "packaging\windows\build_windows.ps1" %*
if errorlevel 1 (echo. & echo 打包失败，请查看上面的错误信息。)
pause
