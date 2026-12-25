@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 goto :failed
set "RUN=import sys, tkinter, pathlib, subprocess; assert sys.version_info >= (3,10), 'Python 3.10+ is required'; tkinter.Tcl(); p=pathlib.Path(sys.executable); w=p.with_name('pythonw.exe'); subprocess.Popen([str(w if w.is_file() else p), 'editor.py'])"
where py.exe >nul 2>nul
if errorlevel 1 goto :python
py -3 -c "%RUN%" >nul 2>nul
if not errorlevel 1 exit /b 0
:python
where python.exe >nul 2>nul
if errorlevel 1 goto :failed
python -c "%RUN%" >nul 2>nul
if not errorlevel 1 exit /b 0
:failed
echo PyWorld Bridge needs Python 3.10 or newer with Tcl/Tk.
echo Install the Windows desktop version from https://www.python.org/downloads/windows/
echo Then open Open-Editor.cmd again.
pause
exit /b 1
