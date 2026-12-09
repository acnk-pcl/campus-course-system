@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
pushd "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" goto venv
python -c "import sys" >nul 2>&1
if errorlevel 1 goto missing
python -m campus %*
goto done
:venv
".venv\Scripts\python.exe" -m campus %*
goto done
:missing
echo 未找到 Python。请安装带 Tcl/Tk 的 Python 3.12+，并执行 pip install -r requirements.txt。
cmd /c exit 1
:done
set "CAMPUS_EXIT=%errorlevel%"
popd
exit /b %CAMPUS_EXIT%