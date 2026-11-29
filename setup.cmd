@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
pushd "%~dp0" || exit /b 1
if not "%~1"=="" goto explicit
py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 goto launcher
python -c "import sys" >nul 2>&1
if errorlevel 1 goto missing
python setup_env.py
goto done
:launcher
py -3.12 setup_env.py
goto done
:explicit
"%~1" setup_env.py %2
goto done
:missing
echo 未找到 Python。请安装带 Tcl/Tk 的 Python 3.12，或向 setup.cmd 传入 python.exe 的完整路径。
cmd /c exit 1
:done
set "CAMPUS_EXIT=%errorlevel%"
popd
exit /b %CAMPUS_EXIT%
