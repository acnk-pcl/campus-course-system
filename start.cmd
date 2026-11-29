@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" goto missing
".venv\Scripts\python.exe" -m campus %*
set "CAMPUS_EXIT=%errorlevel%"
popd
exit /b %CAMPUS_EXIT%
:missing
echo 请先运行 setup.cmd，创建运行环境后再启动。
popd
exit /b 1
